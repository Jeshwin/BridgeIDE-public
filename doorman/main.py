"""Doorman: Canvas OAuth and JWT."""

from datetime import datetime
from uuid import UUID


from aiohttp import web
from aiohttp_cors import setup as cors_setup, ResourceOptions

from auth_jwt import create_token, decode_token
from canvas_client import CanvasAPI, CanvasOAuth2
from config import CANVAS_SCOPE, settings
from db import (
    clear_user_refresh_token,
    get_or_create_user_by_canvas,
    get_or_create_user_by_email,
    get_user_by_id,
    get_user_refresh_token,
)


def _oauth() -> CanvasOAuth2:
    return CanvasOAuth2(
        settings.canvas_base_url,
        settings.canvas_client_id,
        settings.canvas_client_secret,
        settings.canvas_redirect_uri,
    )


def _redirect_with_cookie(location: str, user_id: str) -> web.Response:
    r = web.HTTPFound(location=location)
    r.set_cookie(
        "bid_uid",
        user_id,
        max_age=365 * 24 * 3600,
        path="/",
        samesite="Lax",
        httponly=True,
    )
    return r


async def health(_: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})


async def auth_canvas_start(request: web.Request) -> web.Response:
    bid_uid = request.cookies.get("bid_uid")
    if bid_uid:
        try:
            user_id = UUID(bid_uid)
            pair = await get_user_refresh_token(user_id)
            if pair:
                user_dict, refresh_token = pair
                token_data = await _oauth().refresh_access_token(refresh_token)
                access = token_data.get("access_token")
                if access:
                    await CanvasAPI(settings.canvas_base_url, access).get_current_user()
                    jwt_token = create_token(user_id=user_id, email=user_dict["email"])
                    return _redirect_with_cookie(
                        f"{settings.frontend_url}/auth/callback?token={jwt_token}",
                        str(user_id),
                    )
        except Exception:
            try:
                await clear_user_refresh_token(UUID(bid_uid))
            except (ValueError, Exception):
                pass
    return web.HTTPFound(location=_oauth().get_authorization_url(scope=CANVAS_SCOPE))


async def auth_canvas_callback(request: web.Request) -> web.Response:
    code = request.query.get("code")
    if not code:
        raise web.HTTPBadRequest(text="Missing code")
    try:
        token_data = await _oauth().exchange_code_for_token(code)
    except Exception as e:
        raise web.HTTPBadRequest(text=f"Token exchange failed: {e}")
    access = token_data.get("access_token")
    if not access:
        raise web.HTTPBadRequest(text="No access token")
    try:
        canvas_user = await CanvasAPI(
            settings.canvas_base_url, access
        ).get_current_user()
    except Exception as e:
        raise web.HTTPBadRequest(text=f"Failed to get user: {e}")
    canvas_id = canvas_user.get("id")
    if not canvas_id:
        raise web.HTTPBadRequest(text="Invalid user response")
    user = await get_or_create_user_by_canvas(
        canvas_id=int(canvas_id),
        email=canvas_user.get("primary_email")
        or canvas_user.get("login_id")
        or canvas_user.get("email")
        or f"canvas-{canvas_id}@placeholder.local",
        name=canvas_user.get("name") or f"Canvas User {canvas_id}",
        avatar_url=canvas_user.get("avatar_url"),
        refresh_token=token_data.get("refresh_token"),
    )
    jwt_token = create_token(user_id=UUID(user["id"]), email=user["email"])
    return _redirect_with_cookie(
        f"{settings.frontend_url}/auth/callback?token={jwt_token}", user["id"]
    )


async def auth_dev_login(request: web.Request) -> web.Response:
    if not settings.dev_auth_bypass:
        raise web.HTTPNotFound()

    email = request.query.get("email", "").strip()
    display_name = request.query.get("display_name", "").strip()
    user_id_str = request.query.get("user_id", "").strip()
    is_teacher_str = request.query.get("is_teacher", "false").lower()
    is_teacher = is_teacher_str in ("true", "1", "yes")

    if not email:
        raise web.HTTPBadRequest(text="email is required")
    if not display_name:
        display_name = email.split("@")[0]

    user_id: UUID | None = None
    if user_id_str:
        try:
            user_id = UUID(user_id_str)
        except ValueError:
            raise web.HTTPBadRequest(text="user_id must be a valid UUID")

    user = await get_or_create_user_by_email(
        email=email, display_name=display_name, user_id=user_id, is_teacher=is_teacher
    )
    jwt_token = create_token(user_id=UUID(user["id"]), email=user["email"])
    return web.HTTPFound(
        location=f"{settings.frontend_url}/auth/callback?token={jwt_token}"
    )


async def me(request: web.Request) -> web.Response:
    token = request.headers.get("Authorization")
    if token and token.startswith("Bearer "):
        token = token.split(" ", 1)[1]
    if not token:
        token = request.query.get("token")
    if not token:
        raise web.HTTPUnauthorized(text="Missing token")
    payload = decode_token(token)
    if not payload:
        raise web.HTTPUnauthorized(text="Invalid token")
    try:
        user_id = UUID(payload["sub"])
    except (ValueError, KeyError):
        raise web.HTTPUnauthorized(text="Invalid token")
    user = await get_user_by_id(user_id)
    if not user:
        raise web.HTTPUnauthorized(text="User not found")
    return web.json_response(user)


def _bearer_token(request: web.Request) -> str | None:
    auth = request.headers.get("Authorization")
    if auth and auth.startswith("Bearer "):
        return auth.split(" ", 1)[1]
    return request.query.get("token")


async def _require_user(request: web.Request) -> tuple[UUID, dict]:
    token = _bearer_token(request)
    if not token:
        raise web.HTTPUnauthorized(text="Missing token")
    payload = decode_token(token)
    if not payload:
        raise web.HTTPUnauthorized(text="Invalid token")
    try:
        user_id = UUID(payload["sub"])
    except (ValueError, KeyError):
        raise web.HTTPUnauthorized(text="Invalid token")
    user = await get_user_by_id(user_id)
    if not user:
        raise web.HTTPUnauthorized(text="User not found")
    return user_id, user


async def _canvas_api_for_user(user_id: UUID) -> CanvasAPI:
    pair = await get_user_refresh_token(user_id)
    if not pair:
        raise web.HTTPUnauthorized(text="No Canvas session; sign in again")
    _, refresh_token = pair
    try:
        token_data = await _oauth().refresh_access_token(refresh_token)
    except Exception:
        await clear_user_refresh_token(user_id)
        raise web.HTTPUnauthorized(text="Canvas session expired; sign in again")
    access = token_data.get("access_token")
    if not access:
        raise web.HTTPUnauthorized(text="Canvas session invalid; sign in again")
    return CanvasAPI(settings.canvas_base_url, access)


def _format_due(s: str | None) -> str:
    if not s:
        return "—"
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).strftime(
            "%B %d, %Y %I:%M %p"
        )
    except Exception:
        return s or "—"


def _role_from_enrollments(enrollments: list, canvas_id: int) -> str:
    cid = str(canvas_id)
    for e in enrollments:
        if str(e.get("user_id")) != cid:
            continue
        t = (e.get("type") or e.get("role") or "") or ""
        if "Teacher" in t or "Designer" in t:
            return "Teacher"
        if "Ta" in t:
            return "TA"
        if "Student" in t:
            return "Student"
        if "Observer" in t:
            return "Observer"
    return "—"


def _group_ids(e: dict) -> list[int]:
    gids = e.get("group_ids") or (e.get("user") or {}).get("group_ids") or []
    return [int(x) for x in gids if x is not None]


def _enrollment_canvas_user_id(e: dict) -> str | None:
    """Canvas enrollment may expose user_id at top level or under user."""
    uid = e.get("user_id")
    if uid is None and isinstance(e.get("user"), dict):
        uid = e["user"].get("id")
    if uid is None:
        return None
    return str(uid)


def _assignment_row_id(assignment: dict) -> int | None:
    raw = assignment.get("id")
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _membership_canvas_user_id(m: dict) -> int | None:
    """Canvas GroupMembership may use user_id or nested user.id."""
    uid = m.get("user_id")
    if uid is None and isinstance(m.get("user"), dict):
        uid = m["user"].get("id")
    if uid is None:
        return None
    try:
        return int(uid)
    except (TypeError, ValueError):
        return None


async def _canvas_user_in_group(
    api: CanvasAPI, group_id: int, canvas_user_id: int
) -> bool:
    """True if this Canvas user is in the group (self groups list, then full membership scan)."""
    cid = int(canvas_user_id)

    try:
        for g in await api.get_current_user_groups():
            if int(g.get("id") or 0) == int(group_id):
                return True
    except Exception:
        pass

    try:
        for m in await api.get_group_memberships(group_id):
            if _membership_canvas_user_id(m) != cid:
                continue
            ws = (m.get("workflow_state") or "").lower()
            if ws in ("deleted", "rejected"):
                continue
            return True
    except Exception:
        pass

    return False


async def _resolve_group_canvas_id_for_assignment(
    api: CanvasAPI,
    assignment: dict,
    my_gids: set[int],
) -> int | None:
    """Resolve Canvas group id for this assignment (category match, else any enrolled group)."""
    gcid = assignment.get("group_category_id")
    group_canvas_id = None
    if gcid:
        try:
            for g in await api.get_group_category_groups(int(gcid)):
                gid = int(g["id"]) if g.get("id") is not None else None
                if gid and gid in my_gids:
                    group_canvas_id = gid
                    break
        except Exception:
            pass
        if group_canvas_id is None and my_gids:
            group_canvas_id = min(my_gids)
    elif my_gids:
        group_canvas_id = min(my_gids)
    return group_canvas_id


async def api_courses(request: web.Request) -> web.Response:
    _, user = await _require_user(request)
    canvas_id = user.get("canvas_id")
    if not canvas_id:
        # Dev users (no Canvas account) get a single stub course
        role = "Teacher" if user.get("is_teacher") else "Student"
        return web.json_response(
            [{"id": 1, "name": "Dev Course", "course_code": "DEV101", "role": role}]
        )
    api = await _canvas_api_for_user(UUID(user["id"]))
    try:
        courses = await api.get_user_courses()
    except Exception as e:
        raise web.HTTPServiceUnavailable(text=str(e))
    result = []
    for c in courses:
        cid = c.get("id")
        if cid is None:
            continue
        try:
            enrollments = await api.get_course_enrollments(int(cid))
            role = _role_from_enrollments(enrollments, canvas_id)
        except Exception:
            role = "—"
        result.append(
            {
                "id": cid,
                "name": c.get("name") or c.get("course_code") or "Course",
                "course_code": c.get("course_code"),
                "role": role,
            }
        )
    return web.json_response(result)


async def api_course_detail(request: web.Request) -> web.Response:
    _, user = await _require_user(request)
    canvas_id = user.get("canvas_id")
    try:
        course_id = int(request.match_info["course_id"])
    except (ValueError, KeyError):
        raise web.HTTPBadRequest(text="Invalid course id")

    # Dev users (no Canvas account) get a stub response using their is_teacher flag
    if not canvas_id:
        dev_is_teacher = bool(user.get("is_teacher", False))
        return web.json_response(
            {
                "course": {
                    "id": course_id,
                    "name": "Dev Course"
                    if course_id == 1
                    else f"Dev Course {course_id}",
                    "course_code": "DEV101" if course_id == 1 else f"DEV{course_id}",
                },
                "assignments": [
                    {
                        "id": 1,
                        "name": "Dev Assignment",
                        "due_at": "—",
                        "group_name": "—",
                        "group_canvas_id": None,
                    }
                ]
                if course_id == 1
                else [],
                "is_teacher": dev_is_teacher,
                "is_staff": dev_is_teacher,
            }
        )

    api = await _canvas_api_for_user(UUID(user["id"]))
    try:
        course = await api.get_course(course_id)
        assignments = await api.get_course_assignments(course_id)
        enrollments = await api.get_course_enrollments(
            course_id, include_group_ids=True
        )
        # users = {u["id"]: u for u in await api.get_course_users(course_id)}
    except Exception as e:
        raise web.HTTPServiceUnavailable(text=str(e))

    my_gids: set[int] = set()
    cid_str = str(canvas_id)
    for e in enrollments:
        if _enrollment_canvas_user_id(e) != cid_str:
            continue
        my_gids.update(_group_ids(e))
    my_group_names: dict[int, str] = {}
    try:
        for g in await api.get_current_user_groups():
            if int(g.get("course_id") or 0) == course_id:
                gid = int(g["id"])
                my_gids.add(gid)
                my_group_names[gid] = g.get("name") or f"Group {gid}"
    except Exception:
        pass

    role = _role_from_enrollments(
        [e for e in enrollments if str(e.get("user_id")) == str(canvas_id)],
        canvas_id,
    )
    is_teacher = role == "Teacher"
    is_staff = role in ("Teacher", "TA")

    rows = []
    for a in assignments:
        due_at = _format_due(a.get("due_at"))
        group_canvas_id = await _resolve_group_canvas_id_for_assignment(api, a, my_gids)
        group_name = "—"
        if group_canvas_id is not None:
            group_name = (
                my_group_names.get(group_canvas_id) or f"Group {group_canvas_id}"
            )
        rows.append(
            {
                "id": a.get("id"),
                "name": a.get("name") or "Assignment",
                "due_at": due_at,
                "group_name": group_name,
                "group_canvas_id": group_canvas_id,
            }
        )
    return web.json_response(
        {
            "course": {
                "id": course.get("id"),
                "name": course.get("name") or course.get("course_code") or "Course",
                "course_code": course.get("course_code"),
            },
            "assignments": rows,
            "is_teacher": is_teacher,
            "is_staff": is_staff,
        }
    )


async def api_assignment_roster(request: web.Request) -> web.Response:
    """List the course roster for an assignment, plus group membership when applicable.

    Caller must be staff (Teacher or TA). Used by the instructor assignment view
    to show every student's workspace status alongside students who have not yet
    started.
    """
    _, user = await _require_user(request)
    canvas_id = user.get("canvas_id")
    try:
        course_id = int(request.match_info["course_id"])
        assignment_id = int(request.match_info["assignment_id"])
    except (ValueError, KeyError):
        raise web.HTTPBadRequest(text="Invalid course_id or assignment_id")

    # Dev users (no Canvas) — return empty shape so the FE doesn't branch
    if not canvas_id:
        if not user.get("is_teacher", False):
            raise web.HTTPForbidden(text="Staff only")
        return web.json_response(
            {"is_group_assignment": False, "students": [], "groups": []}
        )

    api = await _canvas_api_for_user(UUID(user["id"]))
    try:
        enrollments = await api.get_course_enrollments(course_id)
    except Exception as e:
        raise web.HTTPServiceUnavailable(text=str(e))

    role = _role_from_enrollments(
        [e for e in enrollments if str(e.get("user_id")) == str(canvas_id)],
        canvas_id,
    )
    if role not in ("Teacher", "TA"):
        raise web.HTTPForbidden(text="Staff only")

    try:
        assignments = await api.get_course_assignments(course_id)
    except Exception as e:
        raise web.HTTPServiceUnavailable(text=str(e))

    assignment = next((a for a in assignments if a.get("id") == assignment_id), None)
    if assignment is None:
        raise web.HTTPNotFound(text="Assignment not found in course")

    try:
        users = await api.get_course_users(course_id)
    except Exception as e:
        raise web.HTTPServiceUnavailable(text=str(e))

    students = [
        {
            "canvas_id": int(u["id"]),
            "name": u.get("name") or u.get("sortable_name") or f"User {u['id']}",
            "email": u.get("email"),
        }
        for u in users
        if u.get("id") is not None
    ]

    gcid = assignment.get("group_category_id")
    is_group_assignment = gcid is not None
    groups: list[dict] = []
    if is_group_assignment:
        try:
            raw_groups = await api.get_group_category_groups(int(gcid))
        except Exception as e:
            raise web.HTTPServiceUnavailable(text=str(e))
        for g in raw_groups:
            gid = g.get("id")
            if gid is None:
                continue
            try:
                members_raw = await api.get_group_users(int(gid))
            except Exception:
                members_raw = []
            members = [
                {
                    "canvas_id": int(m["id"]),
                    "name": m.get("name")
                    or m.get("sortable_name")
                    or f"User {m['id']}",
                }
                for m in members_raw
                if m.get("id") is not None
            ]
            groups.append(
                {
                    "group_canvas_id": int(gid),
                    "name": g.get("name") or f"Group {gid}",
                    "members": members,
                }
            )

    return web.json_response(
        {
            "is_group_assignment": is_group_assignment,
            "students": students,
            "groups": groups,
        }
    )


async def api_assignment_group_access(request: web.Request) -> web.Response:
    """GET /api/courses/{course_id}/assignments/{assignment_id}/group-access?group_canvas_id=N

    Returns whether the caller may use a shared group project for this assignment.
    Used by Foundry before provisioning a group workspace. Dev users (no Canvas)
    are allowed so local multi-user testing still works.
    """
    _, user = await _require_user(request)
    canvas_id = user.get("canvas_id")
    try:
        course_id = int(request.match_info["course_id"])
        assignment_id = int(request.match_info["assignment_id"])
    except (KeyError, ValueError):
        raise web.HTTPBadRequest(text="Invalid course or assignment id")
    raw_gid = request.rel_url.query.get("group_canvas_id", "").strip()
    if not raw_gid:
        raise web.HTTPBadRequest(text="group_canvas_id is required")
    try:
        want_gid = int(raw_gid)
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid group_canvas_id")

    if not canvas_id:
        return web.json_response({"allowed": True})

    api = await _canvas_api_for_user(UUID(user["id"]))
    try:
        assignments = await api.get_course_assignments(course_id)
        enrollments = await api.get_course_enrollments(
            course_id, include_group_ids=True
        )
    except Exception as e:
        raise web.HTTPServiceUnavailable(text=str(e))

    my_gids: set[int] = set()
    cid_str = str(canvas_id)
    for e in enrollments:
        if _enrollment_canvas_user_id(e) != cid_str:
            continue
        my_gids.update(_group_ids(e))
    my_group_names: dict[int, str] = {}
    try:
        for g in await api.get_current_user_groups():
            if int(g.get("course_id") or 0) == course_id:
                gid = int(g["id"])
                my_gids.add(gid)
                my_group_names[gid] = g.get("name") or f"Group {gid}"
    except Exception:
        pass

    a = next(
        (x for x in assignments if _assignment_row_id(x) == assignment_id),
        None,
    )
    if not a:
        return web.json_response({"allowed": False, "reason": "assignment_not_found"})

    if want_gid in my_gids:
        return web.json_response({"allowed": True})

    if await _canvas_user_in_group(api, want_gid, int(canvas_id)):
        return web.json_response({"allowed": True})

    return web.json_response({"allowed": False, "reason": "not_group_member"})


def create_app() -> web.Application:
    app = web.Application()
    origins = [s.strip() for s in settings.doorman_cors_origins.split(",") if s.strip()]
    opts = ResourceOptions(
        allow_credentials=True, expose_headers="*", allow_headers="*"
    )
    defaults = {"*": opts} if "*" in origins else {o: opts for o in origins}
    cors_setup(app, defaults=defaults)
    app.router.add_get("/health", health)
    app.router.add_get("/auth/canvas", auth_canvas_start)
    app.router.add_get("/auth/canvas/callback", auth_canvas_callback)
    app.router.add_get("/auth/dev/login", auth_dev_login)
    app.router.add_get("/me", me)
    app.router.add_get("/api/courses", api_courses)
    app.router.add_get("/api/courses/{course_id}", api_course_detail)
    app.router.add_get(
        "/api/courses/{course_id}/assignments/{assignment_id}/roster",
        api_assignment_roster,
    )
    app.router.add_get(
        "/api/courses/{course_id}/assignments/{assignment_id}/group-access",
        api_assignment_group_access,
    )
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host=settings.doorman_host, port=settings.doorman_port)

"""Foundry project routes — provision and retrieve student project containers."""

from uuid import uuid4

import httpx
import jwt
from aiohttp import web
import aiohttp

from db.db import (
    get_assignment_environment,
    get_project_by_slug_full,
    get_environment_by_project_slug,
    get_project_for_group,
    get_project_for_user,
    create_project,
    list_projects_for_assignment as db_list_projects_for_assignment,
    update_project_status,
)


def _bearer_token(request: web.Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth.split(" ", 1)[1]
    return None


def _require_user(request: web.Request) -> tuple[str, str, bool]:
    """Decode JWT, return (user_id, bearer_token, is_teacher). Raises HTTPUnauthorized on failure."""
    token = _bearer_token(request)
    if not token:
        raise web.HTTPUnauthorized(text="Missing token")
    config = request.app["config"]
    if not config.doorman_secret_key:
        raise web.HTTPInternalServerError(text="Auth not configured")
    try:
        payload = jwt.decode(
            token,
            config.doorman_secret_key,
            algorithms=[config.doorman_jwt_algorithm],
        )
    except jwt.InvalidTokenError:
        raise web.HTTPUnauthorized(text="Invalid token")
    user_id = payload.get("sub")
    if not user_id:
        raise web.HTTPUnauthorized(text="Invalid token payload")
    is_teacher = bool(payload.get("is_teacher", False))
    return user_id, token, is_teacher


async def _verify_group_membership_with_doorman(
    config,
    token: str,
    course_id: int,
    assignment_id: int,
    group_canvas_id: int,
) -> dict[str, object] | None:
    """Ask Doorman whether this user may attach to a shared group project.

    Returns None if allowed, or a JSON-serializable error payload for HTTP 403.
    """
    base = (config.foundry_doorman_url or "").strip()
    if not base:
        return None
    url = (
        f"{base.rstrip('/')}/api/courses/{course_id}/assignments/"
        f"{assignment_id}/group-access"
    )
    try:
        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(
                url,
                params={"group_canvas_id": group_canvas_id},
                headers={"Authorization": f"Bearer {token}"},
            ) as resp:
                if resp.status != 200:
                    text = await resp.text()
                    return {
                        "error": "group_access_check_failed",
                        "message": text or "Could not verify group membership",
                        "http_status": resp.status,
                    }
                data = await resp.json()
    except aiohttp.ClientError as e:
        raise web.HTTPBadGateway(text=f"Group access check failed: {e}") from e

    if not data.get("allowed"):
        reason = data.get("reason", "")
        msg = {
            "assignment_not_found": "That assignment was not found in this Canvas course.",
            "not_group_member": "You are not in that Canvas group for this assignment.",
        }.get(reason, "Group access was denied.")
        out: dict[str, object] = {
            "error": "group_access_denied",
            "reason": reason,
            "message": msg,
        }
        return out
    return None


async def _verify_staff(request: web.Request, course_id: int) -> None:
    """Confirm caller is staff (Teacher/TA) for the given course via Doorman.

    Raises HTTPUnauthorized / HTTPForbidden / HTTPServiceUnavailable.
    """
    token = _bearer_token(request)
    if not token:
        raise web.HTTPUnauthorized(text="Missing token")
    base = request.app["config"].foundry_doorman_url.rstrip("/")
    url = f"{base}/api/courses/{course_id}"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(url, headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as exc:
        raise web.HTTPServiceUnavailable(text=f"Role check failed: {exc}")
    if r.status_code == 401:
        raise web.HTTPUnauthorized(text="Doorman rejected token")
    if r.status_code >= 500:
        raise web.HTTPServiceUnavailable(text="Doorman unavailable")
    if r.status_code >= 400:
        raise web.HTTPForbidden(text="Not authorized for this course")
    try:
        data = r.json()
    except ValueError:
        raise web.HTTPServiceUnavailable(text="Invalid Doorman response")
    if not data.get("is_staff"):
        raise web.HTTPForbidden(text="Staff only")


async def get_or_create_project(request: web.Request) -> web.Response:
    """GET /api/projects/me/{course_id}/{assignment_id}

    Finds or creates a student project container for the given assignment.
    For group assignments, pass ?group_canvas_id={int} to share a project
    among group members.

    Returns the project metadata including the slug used to connect via Socket.IO.
    """
    user_id, token, is_teacher = _require_user(request)

    try:
        course_id = int(request.match_info["course_id"])
        assignment_id = int(request.match_info["assignment_id"])
    except (KeyError, ValueError):
        raise web.HTTPBadRequest(text="Invalid course_id or assignment_id")

    # Parse optional group_canvas_id query param
    group_canvas_id: int | None = None
    raw_gid = request.rel_url.query.get("group_canvas_id")
    if raw_gid:
        try:
            group_canvas_id = int(raw_gid)
        except ValueError:
            raise web.HTTPBadRequest(text="Invalid group_canvas_id")

    pool = request.app["db"]
    config = request.app["config"]
    container_manager = request.app.get("container_manager")

    # 1. Look up environment for this assignment
    env = await get_assignment_environment(pool, course_id, assignment_id)
    if env is None:
        raise web.HTTPNotFound(text="No environment assigned to this assignment")

    # 2. Check environment is ready
    if env["build_status"] != "ready":
        return web.json_response(
            {
                "error": "Environment is still building",
                "build_status": env["build_status"],
            },
            status=409,
        )

    # 3. Look up existing project
    project: dict | None = None
    if group_canvas_id is not None:
        project = await get_project_for_group(
            pool, group_canvas_id, course_id, assignment_id
        )
        if project is None and not is_teacher:
            # First user to create this group workspace — Canvas must confirm membership.
            # Additional members join the same DB row once it exists; skip strict re-check
            # (Canvas APIs are inconsistent across accounts).
            # Instructors bypass the group membership check entirely.
            group_denied = await _verify_group_membership_with_doorman(
                config, token, course_id, assignment_id, group_canvas_id
            )
            if group_denied is not None:
                return web.json_response(group_denied, status=403)
    else:
        project = await get_project_for_user(pool, user_id, course_id, assignment_id)

    if project is not None:
        # Project exists — ensure container is running
        if container_manager is not None:
            await container_manager.start_project_container(project["id"])
        await update_project_status(pool, project["id"], "running")
        project["status"] = "running"
        return web.json_response(project)

    # 4. First time — create project
    if container_manager is None:
        raise web.HTTPServiceUnavailable(text="Container manager not available")

    if not env.get("docker_image"):
        raise web.HTTPConflict(text="Environment image not built yet")

    project_id = str(uuid4())
    slug = f"proj-{project_id[:8]}"
    container_name = f"project-{project_id[:8]}"

    # Create and start the Docker container.
    # Starter files reach /workspace via Docker's named-volume seeding: the image
    # has COPY workspace/ /workspace/, and Docker populates the named volume from
    # the image on first use automatically.
    container_id = await container_manager.create_project_container(
        project_id=project_id,
        template_image=env["docker_image"],
    )
    if container_id is None:
        raise web.HTTPInternalServerError(text="Failed to create project container")

    started = await container_manager.start_project_container(project_id)
    if not started:
        raise web.HTTPInternalServerError(text="Failed to start project container")

    # Persist project to DB
    project = await create_project(
        pool,
        {
            "id": project_id,
            "name": slug,
            "slug": slug,
            "user_id": user_id,
            "group_canvas_id": group_canvas_id,
            "environment_id": env["id"],
            "course_id": course_id,
            "assignment_id": assignment_id,
            "container_name": container_name,
            "working_dir": "/workspace",
            "docker_image": env["docker_image"],
            "status": "running",
        },
    )

    return web.json_response(project, status=201)


async def list_projects_for_assignment(request: web.Request) -> web.Response:
    """GET /api/projects/course/{course_id}/assignment/{assignment_id}

    Staff-only. Returns every project for a course/assignment, joined with the
    owner user's display info. Powers the instructor assignment list page.
    """
    _require_user(request)
    try:
        course_id = int(request.match_info["course_id"])
        assignment_id = int(request.match_info["assignment_id"])
    except (KeyError, ValueError):
        raise web.HTTPBadRequest(text="Invalid course_id or assignment_id")

    await _verify_staff(request, course_id)

    pool = request.app["db"]
    projects = await db_list_projects_for_assignment(pool, course_id, assignment_id)
    return web.json_response(projects)


async def get_project_by_slug(request: web.Request) -> web.Response:
    """GET /api/projects/by-slug/{slug}

    Returns the project for the given slug. Authorized for the project owner OR
    any staff member of the project's course. Ensures the container is running
    before returning so the caller can immediately connect via Socket.IO.
    """
    user_id = _require_user(request)
    slug = request.match_info.get("slug")
    if not slug:
        raise web.HTTPBadRequest(text="Missing slug")

    pool = request.app["db"]
    project = await get_project_by_slug_full(pool, slug)
    if project is None:
        raise web.HTTPNotFound(text="Project not found")

    if str(project["user_id"]) != str(user_id):
        await _verify_staff(request, project["course_id"])

    container_manager = request.app.get("container_manager")
    if container_manager is None:
        raise web.HTTPServiceUnavailable(text="Container manager not available")

    started = await container_manager.start_project_container(project["id"])
    if not started:
        raise web.HTTPServiceUnavailable(text="Failed to start project container")
    await update_project_status(pool, project["id"], "running")
    project["status"] = "running"
    return web.json_response(project)

async def get_project_environment(request: web.Request) -> web.Response:
    """GET /api/projects/{slug}/environment

    Returns the environment linked to the given project slug.
    Used by the IDE to determine locked paths and test script availability.
    """
    _require_user(request)  # validates auth only
    slug = request.match_info["slug"]
    pool = request.app["db"]
    env = await get_environment_by_project_slug(pool, slug)
    if env is None:
        raise web.HTTPNotFound(text="Environment not found for project")
    return web.json_response(env)

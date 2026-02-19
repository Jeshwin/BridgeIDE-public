"""Foundry environment routes."""

import jwt
from aiohttp import web

from db.db import create_environment, list_environments


def _bearer_token(request: web.Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth.split(" ", 1)[1]
    return None


def _require_user(request: web.Request) -> str:
    """Decode JWT, return user_id string. Raises HTTPUnauthorized on failure."""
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
    return user_id


async def post_environment(request: web.Request) -> web.Response:
    """POST /api/environments — create a new instructor environment."""
    user_id = _require_user(request)

    try:
        body = await request.json()
    except Exception:
        raise web.HTTPBadRequest(text="Invalid JSON body")

    name = (body.get("name") or "").strip()
    language = (body.get("language") or "").strip()
    language_version = (body.get("language_version") or "").strip()

    if not name:
        raise web.HTTPBadRequest(text="'name' is required")
    if not language:
        raise web.HTTPBadRequest(text="'language' is required")
    if not language_version:
        raise web.HTTPBadRequest(text="'language_version' is required")

    data = {
        "name": name,
        "language": language,
        "language_version": language_version,
        "packages": body.get("packages", []),
        "file_structure": body.get("file_structure", []),
        "scripts": body.get("scripts", {}),
        "course_id": body.get("course_id"),
        "assignment_id": body.get("assignment_id"),
    }

    pool = request.app["db"]
    env = await create_environment(pool, user_id, data)
    return web.json_response(env, status=201)


async def get_environments(request: web.Request) -> web.Response:
    """GET /api/environments — list environments for authenticated user."""
    user_id = _require_user(request)
    pool = request.app["db"]
    envs = await list_environments(pool, user_id)
    return web.json_response(envs)

"""Foundry assignment-environment mapping routes."""

import json

import jwt
from aiohttp import web

from db.db import get_assignment_environment, upsert_assignment_environment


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


async def get_assignment_env(request: web.Request) -> web.Response:
    """GET /api/assignments/{course_id}/{assignment_id}/environment

    Returns the environment linked to the given assignment, or 404.
    Any authenticated user may call this.
    """
    _require_user(request)
    try:
        course_id = int(request.match_info["course_id"])
        assignment_id = int(request.match_info["assignment_id"])
    except (KeyError, ValueError):
        raise web.HTTPBadRequest(text="Invalid course_id or assignment_id")

    pool = request.app["db"]
    env = await get_assignment_environment(pool, course_id, assignment_id)
    if env is None:
        raise web.HTTPNotFound(text="No environment assigned to this assignment")
    return web.json_response(env)


async def put_assignment_env(request: web.Request) -> web.Response:
    """PUT /api/assignments/{course_id}/{assignment_id}/environment

    Body: {"environment_id": "<uuid>"}
    Links the given environment to the assignment. Instructor only.
    """
    _require_user(request)
    try:
        course_id = int(request.match_info["course_id"])
        assignment_id = int(request.match_info["assignment_id"])
    except (KeyError, ValueError):
        raise web.HTTPBadRequest(text="Invalid course_id or assignment_id")

    try:
        body = await request.json()
    except Exception:
        raise web.HTTPBadRequest(text="Request body must be JSON")

    environment_id = (body.get("environment_id") or "").strip()
    if not environment_id:
        raise web.HTTPBadRequest(text="'environment_id' is required")

    pool = request.app["db"]
    await upsert_assignment_environment(pool, course_id, assignment_id, environment_id)
    return web.json_response({"course_id": course_id, "assignment_id": assignment_id, "environment_id": environment_id})

"""Foundry environment routes."""

import asyncio
import json
from pathlib import Path

import jwt
from aiohttp import web

from db.db import create_environment, get_environment, list_environments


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
    """POST /api/environments — create a new instructor environment.

    Accepts multipart/form-data with parts:
      - spec (application/json): environment fields (name, language, language_version,
        packages, file_structure metadata, scripts metadata, course_id, assignment_id)
      - workspace_files (optional, multiple): starter files copied into /workspace
      - run_files, build_files, test_files (optional, multiple): script files
    """
    user_id = _require_user(request)

    # Parse multipart form
    reader = await request.multipart()
    spec: dict | None = None
    workspace_files: list[tuple[str, bytes]] = []
    phase_files: dict[str, list[tuple[str, bytes]]] = {"run": [], "build": [], "test": []}

    async for part in reader:  # type: ignore[union-attr]
        if part.name == "spec":
            raw = await part.read()
            try:
                spec = json.loads(raw)
            except Exception:
                raise web.HTTPBadRequest(text="'spec' part is not valid JSON")
        elif part.name == "workspace_files":
            content = await part.read()
            filename = part.filename or "unknown"
            workspace_files.append((filename, content))
        elif part.name in ("run_files", "build_files", "test_files"):
            phase = part.name.replace("_files", "")
            content = await part.read()
            filename = part.filename or "unknown"
            phase_files[phase].append((filename, content))

    if spec is None:
        raise web.HTTPBadRequest(text="Missing 'spec' part")

    # Validate required fields
    name = (spec.get("name") or "").strip()
    language = (spec.get("language") or "").strip()
    language_version = (spec.get("language_version") or "").strip()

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
        "packages": spec.get("packages", []),
        "file_structure": spec.get("file_structure", []),
        "scripts": spec.get("scripts", {}),
    }

    # Insert environment row (build_status defaults to 'pending' in DB)
    pool = request.app["db"]
    env = await create_environment(pool, user_id, data)
    env_id = env["id"]

    env_base = Path(request.app["config"].foundry_environments_path) / env_id

    # Write workspace starter files to disk: /app/environments/{env_id}/workspace/{relative_path}
    if workspace_files:
        ws_base = env_base / "workspace"
        for rel_path, content in workspace_files:
            dest = ws_base / rel_path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)

    # Write script files to disk: /app/environments/{env_id}/bridge/{phase}/{relative_path}
    bridge_base = env_base / "bridge"
    for phase, files in phase_files.items():
        for rel_path, content in files:
            dest = bridge_base / phase / rel_path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)

    # Trigger async image build in the background
    image_builder = request.app.get("image_builder")
    if image_builder is not None:
        asyncio.create_task(
            image_builder.build_environment_image(
                pool=pool,
                environment_id=env_id,
                language=env["language"],
                language_version=env["language_version"],
                packages=env["packages"],
                file_structure=env["file_structure"],
                scripts=env["scripts"],
            )
        )

    return web.json_response(env, status=201)


async def get_environments(request: web.Request) -> web.Response:
    """GET /api/environments — list environments for authenticated user."""
    user_id = _require_user(request)
    pool = request.app["db"]
    envs = await list_environments(pool, user_id)
    return web.json_response(envs)


async def get_environment_by_id(request: web.Request) -> web.Response:
    """GET /api/environments/{env_id} — fetch a single environment."""
    _require_user(request)
    env_id = request.match_info["env_id"]
    pool = request.app["db"]
    env = await get_environment(pool, env_id)
    if env is None:
        raise web.HTTPNotFound(text="Environment not found")
    return web.json_response(env)

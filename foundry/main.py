import logging

from aiohttp import web
from aiohttp_cors import setup as cors_setup, ResourceOptions

from config import settings
from db.db import close_db, init_db
from routes.assignments import get_assignment_env, put_assignment_env
from routes.environments import get_environment_by_id, get_environments, post_environment
from routes.projects import (
    get_or_create_project,
    get_project_environment,
    get_project_by_slug,
    list_projects_for_assignment,
)
from services.container_manager import ContainerManager
from services.image_builder import ImageBuilder

logger = logging.getLogger(__name__)


async def health(request: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})


async def init_image_builder(app: web.Application) -> None:
    try:
        app["image_builder"] = ImageBuilder(
            app["config"].foundry_docker_socket,
            app["config"].foundry_environments_path,
        )
    except Exception as exc:
        logger.warning("ImageBuilder unavailable (Docker not connected): %s", exc)
        app["image_builder"] = None


async def close_image_builder(app: web.Application) -> None:
    if app.get("image_builder"):
        app["image_builder"].close()


async def init_container_manager(app: web.Application) -> None:
    try:
        app["container_manager"] = ContainerManager(app["config"].foundry_docker_socket)
    except Exception as exc:
        logger.warning("ContainerManager unavailable (Docker not connected): %s", exc)
        app["container_manager"] = None


async def close_container_manager(app: web.Application) -> None:
    if app.get("container_manager"):
        app["container_manager"].close()


def create_app() -> web.Application:
    app = web.Application()
    app["config"] = settings

    app.on_startup.append(init_db)
    app.on_startup.append(init_image_builder)
    app.on_startup.append(init_container_manager)
    app.on_cleanup.append(close_container_manager)
    app.on_cleanup.append(close_image_builder)
    app.on_cleanup.append(close_db)

    origins = [s.strip() for s in settings.foundry_cors_origins.split(",") if s.strip()]
    opts = ResourceOptions(allow_credentials=True, expose_headers="*", allow_headers="*")
    defaults = {"*": opts} if "*" in origins else {o: opts for o in origins}
    cors_setup(app, defaults=defaults)

    app.router.add_get("/health", health)
    app.router.add_post("/api/environments", post_environment)
    app.router.add_get("/api/environments", get_environments)
    app.router.add_get("/api/environments/{env_id}", get_environment_by_id)
    app.router.add_get("/api/assignments/{course_id}/{assignment_id}/environment", get_assignment_env)
    app.router.add_put("/api/assignments/{course_id}/{assignment_id}/environment", put_assignment_env)
    app.router.add_get("/api/projects/me/{course_id}/{assignment_id}", get_or_create_project)
    app.router.add_get(
        "/api/projects/course/{course_id}/assignment/{assignment_id}",
        list_projects_for_assignment,
    )
    app.router.add_get("/api/projects/by-slug/{slug}", get_project_by_slug)
    app.router.add_get("/api/projects/{slug}/environment", get_project_environment)

    return app


if __name__ == "__main__":
    host = settings.foundry_host
    port = settings.foundry_port
    web.run_app(create_app(), host=host, port=port)

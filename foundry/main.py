from aiohttp import web
from aiohttp_cors import setup as cors_setup, ResourceOptions

from config import settings
from db.db import close_db, init_db
from routes.environments import get_environments, post_environment


async def health(request: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})


def create_app() -> web.Application:
    app = web.Application()
    app["config"] = settings

    app.on_startup.append(init_db)
    app.on_cleanup.append(close_db)

    origins = [s.strip() for s in settings.foundry_cors_origins.split(",") if s.strip()]
    opts = ResourceOptions(allow_credentials=True, expose_headers="*", allow_headers="*")
    defaults = {"*": opts} if "*" in origins else {o: opts for o in origins}
    cors_setup(app, defaults=defaults)

    app.router.add_get("/health", health)
    app.router.add_post("/api/environments", post_environment)
    app.router.add_get("/api/environments", get_environments)

    return app


if __name__ == "__main__":
    host = settings.foundry_host
    port = settings.foundry_port
    web.run_app(create_app(), host=host, port=port)

from aiohttp import web
import os


async def health(request):
    return web.json_response({"status": "ok"})


def create_app():
    app = web.Application()
    app.router.add_get("/health", health)
    return app


if __name__ == "__main__":
    host = os.getenv("FOUNDRY_HOST", "0.0.0.0")
    port = int(os.getenv("FOUNDRY_PORT", "3335"))
    app = create_app()
    web.run_app(app, host=host, port=port)

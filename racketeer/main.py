"""Racketeer - Container Manager Service main entry point."""

import asyncio
import signal
import sys
from contextlib import suppress

from racketeer.services.collab_manager import CollabManager
import socketio
import aiohttp.web

from racketeer.config.settings import Settings
from racketeer.db.db import init_db, close_db, init_lifecycle_pool, close_lifecycle_pool
from racketeer.models.project import ProjectRegistry
from racketeer.services.container_service import ContainerService
from racketeer.services.file_service import FileService
from racketeer.services.terminal_service import TerminalService
from racketeer.services import redis_store, container_lifecycle, idle_monitor, due_date_monitor
from racketeer.adapters.websocket_adapter import WebSocketAdapter
from racketeer.utils.logger import setup_logger, get_logger


# Global references for cleanup
container_service = None
terminal_service = None


async def _node_heartbeat(settings) -> None:
    """Re-register this node's address in Redis every 60s so the TTL stays fresh."""
    while True:
        await asyncio.sleep(60)
        try:
            await redis_store.register_node(settings.node_id, settings.server_addr)
        except Exception as e:
            logger = get_logger()
            logger.warning(f"Node heartbeat failed: {e}")


async def create_app():
    """
    Create and configure the application.

    Returns:
        Tuple of (aiohttp app, settings)
    """
    global container_service, terminal_service

    # Load settings
    settings = Settings()

    # Setup logging
    logger = setup_logger(level=settings.log_level)
    logger.info("Starting Racketeer - Container Manager Service")
    logger.info(f"Version: {__import__('racketeer').__version__}")

    # Initialize project registry
    try:
        project_registry = ProjectRegistry(settings.projects_config_path)
        projects = project_registry.list_projects()
        logger.info(f"Loaded {len(projects)} projects: {', '.join(projects)}")
    except Exception as e:
        logger.error(f"Failed to load project registry: {e}")
        sys.exit(1)

    # Initialize container service
    try:
        container_service = ContainerService(settings.docker_socket, project_registry)
        logger.info("Container service initialized")
    except Exception as e:
        logger.error(f"Failed to initialize container service: {e}")
        sys.exit(1)

    # Initialize file service
    file_service = FileService(container_service, project_registry)
    logger.info("File service initialized")

    # Initialize terminal service
    terminal_service = TerminalService(container_service, project_registry, settings)
    logger.info("Terminal service initialized")

    # Initialize collab manager
    collab_manager = CollabManager()

    # Create Socket.IO server
    sio = socketio.AsyncServer(
        async_mode="aiohttp",
        cors_allowed_origins=settings.cors_origins,
        logger=False,  # Disable Socket.IO's own logging
        engineio_logger=False,
    )
    logger.info("Socket.IO server created")

    # Create aiohttp app
    app = aiohttp.web.Application()

    # Store settings for DB init hook
    app["settings"] = settings

    # Register DB lifecycle hooks
    app.on_startup.append(init_db)
    app.on_cleanup.append(close_db)

    # Register lifecycle startup/cleanup hooks (Redis, lifecycle pool, bg tasks)
    async def startup_lifecycle(app):
        s = app["settings"]
        await redis_store.init_redis(s.redis_url)
        await init_lifecycle_pool(s.database_url)
        container_lifecycle.init_docker_client(s.docker_socket)
        await redis_store.register_node(s.node_id, s.server_addr)
        app["bg_tasks"] = [
            asyncio.create_task(
                idle_monitor.run_idle_monitor(s), name="idle_monitor"
            ),
            asyncio.create_task(
                due_date_monitor.run_due_date_monitor(s), name="due_date_monitor"
            ),
            asyncio.create_task(
                _node_heartbeat(s), name="node_heartbeat"
            ),
        ]

    async def cleanup_lifecycle(app):
        for task in app.get("bg_tasks", []):
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        container_lifecycle.close_docker_client()
        await redis_store.close_redis()
        await close_lifecycle_pool()

    app.on_startup.append(startup_lifecycle)
    app.on_cleanup.append(cleanup_lifecycle)

    # Attach Socket.IO to aiohttp
    sio.attach(app)

    # Initialize WebSocket adapter (db_pool resolved at connection time from app["db"])
    adapter = WebSocketAdapter(
        sio,
        container_service,
        file_service,
        terminal_service,
        project_registry,
        collab_manager,
        app,
    )
    logger.info("WebSocket adapter initialized")

    # Add health check endpoint
    async def health_check(request):
        return aiohttp.web.Response(text="OK")

    app.router.add_get("/health", health_check)

    logger.info(f"Application created, listening on {settings.host}:{settings.port}")

    return app, settings


async def cleanup():
    """Cleanup on shutdown."""
    logger = get_logger()
    logger.info("Shutting down Racketeer...")

    # Cleanup terminal service
    if terminal_service:
        try:
            await terminal_service.cleanup_all()
            logger.info("Terminal service cleanup complete")
        except Exception as e:
            logger.error(f"Error during terminal cleanup: {e}")

    # Close Docker client
    if container_service:
        try:
            container_service.close()
            logger.info("Container service cleanup complete")
        except Exception as e:
            logger.error(f"Error during container cleanup: {e}")

    logger.info("Shutdown complete")


def handle_signal(signum, frame):
    """Handle shutdown signals."""
    logger = get_logger()
    logger.info(f"Received signal {signum}")
    # Schedule cleanup
    asyncio.create_task(cleanup())


def main():
    """Main entry point."""
    # Register signal handlers
    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    # Create and run app
    try:
        app, settings = asyncio.run(create_app())

        # Run the app
        aiohttp.web.run_app(
            app,
            host=settings.host,
            port=settings.port,
            shutdown_timeout=10.0,
        )
    except KeyboardInterrupt:
        pass
    except Exception as e:
        logger = get_logger()
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
    finally:
        # Ensure cleanup happens
        asyncio.run(cleanup())


if __name__ == "__main__":
    main()

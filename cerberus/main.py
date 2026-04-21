"""Cerberus — Container Lifecycle Management Service."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from cerberus.config.settings import Settings
from cerberus.db import db
from cerberus.services import redis_store
from cerberus.services import container_lifecycle
from cerberus.services import idle_monitor
from cerberus.services import due_date_monitor
from cerberus.routers import containers as containers_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

settings = Settings()

# Background task handles
_bg_tasks: list[asyncio.Task] = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle manager."""
    logger.info("Cerberus starting up...")

    # Initialize Redis
    await redis_store.init_redis(settings.redis_url)

    # Initialize DB pool
    if settings.database_url:
        await db.init_pool(settings.database_url)
        logger.info("Database pool initialized")
    else:
        logger.warning("DATABASE_URL not set — DB features disabled")

    # Initialize Docker client
    container_lifecycle.init_docker_client(settings.docker_socket)

    # Inject settings into the containers router
    containers_router.set_settings(settings)

    # Start background tasks
    idle_task = asyncio.create_task(
        idle_monitor.run_idle_monitor(settings),
        name="idle_monitor",
    )
    due_date_task = asyncio.create_task(
        due_date_monitor.run_due_date_monitor(settings),
        name="due_date_monitor",
    )
    _bg_tasks.extend([idle_task, due_date_task])
    logger.info("Background tasks started: idle_monitor, due_date_monitor")

    yield

    # Shutdown
    logger.info("Cerberus shutting down...")

    for task in _bg_tasks:
        task.cancel()
    if _bg_tasks:
        await asyncio.gather(*_bg_tasks, return_exceptions=True)
    _bg_tasks.clear()

    await redis_store.close_redis()
    await db.close_pool()
    container_lifecycle.close_docker_client()

    logger.info("Cerberus shutdown complete")


app = FastAPI(
    title="Cerberus",
    description="Container lifecycle management for BridgeIDE",
    version="1.0.0",
    lifespan=lifespan,
)

# Include routers
app.include_router(containers_router.router)


@app.get("/health")
async def health():
    """Health check endpoint — no auth required."""
    redis_ok = "connected"
    docker_ok = "connected"

    try:
        await redis_store._client.ping()
    except Exception:
        redis_ok = "disconnected"

    try:
        container_lifecycle.docker_client.ping()
    except Exception:
        docker_ok = "disconnected"

    return {
        "status": "ok",
        "redis": redis_ok,
        "docker": docker_ok,
    }

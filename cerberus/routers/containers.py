"""FastAPI router for container lifecycle endpoints."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from cerberus.config.settings import Settings
from cerberus.services import container_lifecycle, redis_store

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/containers")

# Module-level settings reference — injected by main.py at startup
_settings: Settings | None = None


def set_settings(s: Settings) -> None:
    """Called by main.py after settings are loaded."""
    global _settings
    _settings = s


def get_settings() -> Settings:
    return _settings


async def verify_token(
    x_internal_token: Annotated[str, Header()],
) -> None:
    """Dependency: verify the X-Internal-Token header."""
    if _settings is None:
        raise HTTPException(status_code=503, detail="Service not ready")
    if x_internal_token != _settings.cerberus_internal_token:
        raise HTTPException(status_code=403, detail="Forbidden")


AuthDep = Annotated[None, Depends(verify_token)]


class StopBody(BaseModel):
    reason: str = "manual"


@router.post("/{slug}/start")
async def start_container(slug: str, _: AuthDep):
    """Start the container for the given project slug."""
    logger.info(f"POST /containers/{slug}/start")
    result = await container_lifecycle.start_container(slug, _settings)
    return result


@router.post("/{slug}/stop")
async def stop_container(slug: str, body: StopBody, _: AuthDep):
    """Stop the container for the given project slug."""
    logger.info(f"POST /containers/{slug}/stop (reason={body.reason})")
    result = await container_lifecycle.stop_container(slug, body.reason, _settings)
    return result


@router.get("/{slug}/status")
async def get_status(slug: str, _: AuthDep):
    """Get container status for the given project slug."""
    result = await container_lifecycle.get_container_status(slug, _settings)
    return result


@router.post("/{slug}/heartbeat")
async def heartbeat(slug: str, _: AuthDep):
    """
    Refresh the idle heartbeat for a running container.

    Returns {"ok": True, "read_only": bool} so Racketeer can
    cache the read-only state.
    """
    await redis_store.set_heartbeat(slug, _settings.idle_timeout_seconds)
    read_only = await redis_store.is_readonly(slug)
    return {"ok": True, "read_only": read_only}

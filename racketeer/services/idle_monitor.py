"""Background task: monitor idle containers via Redis keyspace expiry events."""

import logging

from racketeer.services import redis_store
from racketeer.services import container_lifecycle

logger = logging.getLogger(__name__)


async def run_idle_monitor(settings) -> None:
    """
    Subscribe to Redis keyspace expiry events.

    When a container:heartbeat:{slug} key expires, the container has been
    idle for longer than idle_timeout_seconds. Stop it automatically.

    Errors for individual containers are caught so one failure doesn't
    crash the entire monitor.
    """
    logger.info(
        f"Idle monitor started (timeout={settings.idle_timeout_seconds}s)"
    )

    async def _on_heartbeat_expired(slug: str) -> None:
        logger.info(f"Idle timeout triggered for slug '{slug}' — stopping container")
        try:
            result = await container_lifecycle.stop_container(
                slug=slug,
                reason="idle",
                settings=settings,
            )
            logger.info(f"Idle shutdown result for '{slug}': {result}")
        except Exception as e:
            logger.error(
                f"Failed to idle-stop container for slug '{slug}': {e}",
                exc_info=True,
            )

    # subscribe_to_expirations is an infinite loop
    await redis_store.subscribe_to_expirations(_on_heartbeat_expired)

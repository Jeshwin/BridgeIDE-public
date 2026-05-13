"""Async Redis wrapper for container state management."""

import logging
from datetime import datetime, timezone

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

_client: aioredis.Redis | None = None


async def init_redis(url: str) -> None:
    """Initialize the module-level Redis client."""
    global _client
    _client = aioredis.from_url(url, decode_responses=True)
    # Verify connectivity
    await _client.ping()
    logger.info(f"Redis connected: {url}")


async def close_redis() -> None:
    """Close the Redis client."""
    global _client
    if _client:
        await _client.aclose()
        _client = None
        logger.info("Redis connection closed")


async def get_container_state(slug: str) -> dict | None:
    """
    Get container state from Redis.

    Returns None if no state exists for the slug.
    """
    key = f"container:state:{slug}"
    data = await _client.hgetall(key)
    if not data:
        return None
    return data


async def set_container_state(
    slug: str, status: str, node_id: str, container_name: str
) -> None:
    """Set container state in Redis hash."""
    key = f"container:state:{slug}"
    now = datetime.now(timezone.utc).isoformat()
    await _client.hset(
        key,
        mapping={
            "status": status,
            "node_id": node_id,
            "container_name": container_name,
            "started_at": now,
        },
    )


async def clear_container_state(slug: str) -> None:
    """Delete container state from Redis."""
    await _client.delete(f"container:state:{slug}")


async def acquire_lock(slug: str, instance_id: str, ttl: int = 30) -> bool:
    """
    Attempt to acquire a distributed lock for the given slug.

    Returns True if acquired, False otherwise.
    Uses SET NX EX for atomic acquisition.
    """
    key = f"container:lock:{slug}"
    result = await _client.set(key, instance_id, nx=True, ex=ttl)
    return result is True


async def release_lock(slug: str) -> None:
    """Release the distributed lock for the given slug."""
    await _client.delete(f"container:lock:{slug}")


async def set_heartbeat(slug: str, idle_timeout: int) -> None:
    """
    Set/refresh heartbeat key with idle_timeout TTL.

    When this key expires, the idle monitor will stop the container.
    """
    key = f"container:heartbeat:{slug}"
    now = datetime.now(timezone.utc).isoformat()
    await _client.setex(key, idle_timeout, now)


async def delete_heartbeat(slug: str) -> None:
    """Delete heartbeat key for a container."""
    await _client.delete(f"container:heartbeat:{slug}")


async def set_readonly(slug: str) -> None:
    """Mark a container as read-only in Redis."""
    await _client.set(f"container:readonly:{slug}", "1")


async def is_readonly(slug: str) -> bool:
    """Check if a container is marked read-only in Redis."""
    result = await _client.exists(f"container:readonly:{slug}")
    return bool(result)


async def register_node(node_id: str, addr: str, ttl: int = 120) -> None:
    """Register this node's address so other nodes can proxy to it."""
    await _client.setex(f"node:{node_id}:addr", ttl, addr)


async def get_node_addr(node_id: str) -> str | None:
    """Return the addr string for a node, or None if not found/expired."""
    return await _client.get(f"node:{node_id}:addr")


async def claim_project(project_name: str, node_id: str, ttl: int = 86400) -> bool:
    """
    Atomically claim ownership of a project container for this node.

    Returns True if this node claimed it, False if another node already owns it.
    """
    result = await _client.set(
        f"project:{project_name}:owner", node_id, nx=True, ex=ttl
    )
    return result is True


async def get_project_owner(project_name: str) -> str | None:
    """Return the node_id that owns this project container."""
    return await _client.get(f"project:{project_name}:owner")


async def release_project(project_name: str) -> None:
    """Release project ownership when the container stops."""
    await _client.delete(f"project:{project_name}:owner")


async def subscribe_to_expirations(callback) -> None:
    """
    Subscribe to Redis keyspace expiry events.

    Calls callback(slug) when a container:heartbeat:{slug} key expires.
    This is an infinite loop and should be run as a background task.
    """
    pubsub = _client.pubsub()
    await pubsub.subscribe("__keyevent@0__:expired")
    logger.info("Subscribed to Redis keyspace expiry events")

    try:
        async for message in pubsub.listen():
            if message["type"] != "message":
                continue
            expired_key = message["data"]
            if not isinstance(expired_key, str):
                continue
            prefix = "container:heartbeat:"
            if expired_key.startswith(prefix):
                slug = expired_key[len(prefix):]
                logger.info(f"Heartbeat expired for container: {slug}")
                try:
                    await callback(slug)
                except Exception as e:
                    logger.error(
                        f"Error in expiry callback for slug '{slug}': {e}",
                        exc_info=True,
                    )
    except Exception as e:
        logger.error(f"Redis expiry subscription error: {e}", exc_info=True)
    finally:
        await pubsub.unsubscribe("__keyevent@0__:expired")
        await pubsub.aclose()

"""Container lifecycle management — start, stop, status via Docker SDK and Redis."""

import asyncio
import logging
import uuid

import docker
from docker.errors import DockerException, NotFound, APIError

from racketeer.services import redis_store
from racketeer.db import db

logger = logging.getLogger(__name__)

# Module-level Docker client — initialized on startup
docker_client: docker.DockerClient | None = None

_INSTRUCTOR_SETUP_SCRIPT = """
set -e
id -u instructor >/dev/null 2>&1 || useradd -r -s /bin/bash -m instructor
usermod -aG runner instructor 2>/dev/null || true
chmod -R g+rwX /workspace 2>/dev/null || true
mkdir -p /bridge/test
chown -R instructor:instructor /bridge/test 2>/dev/null || true
chmod -R u+rwx /bridge/test 2>/dev/null || true
"""


class ContainerLifecycleError(Exception):
    def __init__(self, message: str, status_code: int = 500):
        super().__init__(message)
        self.status_code = status_code


def init_docker_client(docker_socket: str) -> None:
    """Initialize the module-level Docker client."""
    global docker_client
    try:
        if docker_socket.startswith("unix://"):
            docker_client = docker.DockerClient(base_url=docker_socket)
        else:
            docker_client = docker.from_env()
        docker_client.ping()
        logger.info(f"Docker client initialized: {docker_socket}")
    except DockerException as e:
        logger.error(f"Failed to initialize Docker client: {e}")
        raise


def close_docker_client() -> None:
    """Close the Docker client."""
    global docker_client
    if docker_client:
        docker_client.close()
        docker_client = None
        logger.info("Docker client closed")


async def start_container(slug: str, settings) -> dict:
    """
    Start a container for the given project slug.

    1. Check Redis for existing running state.
    2. Acquire distributed lock (retry for up to 10s).
    3. Double-check state after acquiring lock (TOCTOU guard).
    4. Look up project from DB.
    5. Start Docker container.
    6. Record state in Redis.
    7. Set heartbeat TTL.
    8. Release lock.
    """
    # Step 1: Fast path — already running
    state = await redis_store.get_container_state(slug)
    if state and state.get("status") == "running":
        logger.info(f"Container already running for slug '{slug}' (from Redis)")
        return {
            "status": "already_running",
            "container_name": state.get("container_name"),
            "node_id": state.get("node_id"),
        }

    # Step 2: Acquire lock with polling (up to 10s)
    instance_id = str(uuid.uuid4())
    lock_acquired = False
    deadline = asyncio.get_event_loop().time() + 10.0
    while asyncio.get_event_loop().time() < deadline:
        if await redis_store.acquire_lock(slug, instance_id):
            lock_acquired = True
            break
        await asyncio.sleep(0.5)

    if not lock_acquired:
        raise ContainerLifecycleError(
            f"Could not acquire lock for container '{slug}' after 10 seconds",
            status_code=409,
        )

    try:
        # Step 3: Double-check after acquiring lock (TOCTOU)
        state = await redis_store.get_container_state(slug)
        if state and state.get("status") == "running":
            logger.info(f"Container already running for slug '{slug}' (post-lock check)")
            return {
                "status": "already_running",
                "container_name": state.get("container_name"),
                "node_id": state.get("node_id"),
            }

        # Step 4: Look up project from DB
        project = await db.get_project_by_slug_lifecycle(slug)
        if not project:
            raise ContainerLifecycleError(
                f"Project '{slug}' not found in database",
                status_code=404,
            )

        container_name = project["container_name"]

        # Step 5: Start Docker container
        try:
            container = docker_client.containers.get(container_name)
            container.reload()
            if container.status != "running":
                logger.info(f"Starting container: {container_name}")
                container.start()
                # Give Docker a moment to start
                await asyncio.sleep(0.5)
            else:
                logger.info(f"Container already running at Docker level: {container_name}")

            # Set up instructor unix user (idempotent — safe to re-run)
            loop = asyncio.get_event_loop()
            exec_result = await loop.run_in_executor(
                None,
                lambda: container.exec_run(["sh", "-c", _INSTRUCTOR_SETUP_SCRIPT], user="root"),
            )
            if exec_result.exit_code != 0:
                logger.warning(
                    f"Instructor setup script exited {exec_result.exit_code} for '{container_name}': "
                    f"{exec_result.output.decode(errors='replace')}"
                )
        except NotFound:
            raise ContainerLifecycleError(
                f"Docker container '{container_name}' not found — ensure it was created by Foundry",
                status_code=404,
            )
        except APIError as e:
            logger.error(f"Docker API error starting '{container_name}': {e}")
            raise ContainerLifecycleError(f"Docker error: {e}", status_code=500)

        # Step 6: Record state in Redis
        await redis_store.set_container_state(
            slug=slug,
            status="running",
            node_id=settings.node_id,
            container_name=container_name,
        )

        # Step 7: Set heartbeat TTL
        await redis_store.set_heartbeat(slug, settings.idle_timeout_seconds)

        logger.info(f"Container started for slug '{slug}': {container_name}")
        return {
            "status": "started",
            "container_name": container_name,
            "node_id": settings.node_id,
        }

    finally:
        # Step 8: Always release lock
        await redis_store.release_lock(slug)


async def stop_container(slug: str, reason: str, settings) -> dict:
    """
    Stop a container for the given project slug.

    1. Check Redis state.
    2. Acquire lock.
    3. Stop Docker container.
    4. Clear Redis state and heartbeat.
    5. Release lock.
    """
    # Step 1: Check state
    state = await redis_store.get_container_state(slug)
    if not state or state.get("status") != "running":
        logger.info(f"Container not running for slug '{slug}' (reason: {reason})")
        return {"status": "already_stopped"}

    # Step 2: Acquire lock
    instance_id = str(uuid.uuid4())
    lock_acquired = False
    deadline = asyncio.get_event_loop().time() + 10.0
    while asyncio.get_event_loop().time() < deadline:
        if await redis_store.acquire_lock(slug, instance_id):
            lock_acquired = True
            break
        await asyncio.sleep(0.5)

    if not lock_acquired:
        raise ContainerLifecycleError(
            f"Could not acquire lock for container '{slug}' after 10 seconds",
            status_code=409,
        )

    try:
        # Re-read state post-lock
        state = await redis_store.get_container_state(slug)
        if not state or state.get("status") != "running":
            return {"status": "already_stopped"}

        container_name = state.get("container_name")

        # Step 3: Stop Docker container
        try:
            container = docker_client.containers.get(container_name)
            container.reload()
            if container.status == "running":
                logger.info(
                    f"Stopping container '{container_name}' for slug '{slug}' (reason: {reason})"
                )
                container.stop(timeout=10)
            else:
                logger.info(
                    f"Container '{container_name}' not running (status: {container.status})"
                )
        except NotFound:
            logger.warning(
                f"Container '{container_name}' not found in Docker — clearing Redis state anyway"
            )
        except APIError as e:
            logger.error(f"Docker API error stopping '{container_name}': {e}")
            raise ContainerLifecycleError(f"Docker error: {e}", status_code=500)

        # Step 4: Clear Redis state and heartbeat
        await redis_store.clear_container_state(slug)
        await redis_store.delete_heartbeat(slug)

        logger.info(f"Container stopped for slug '{slug}' (reason: {reason})")
        return {"status": "stopped", "reason": reason}

    finally:
        # Step 5: Release lock
        await redis_store.release_lock(slug)


async def get_container_status(slug: str, settings) -> dict:
    """Get full container status from Redis, including read-only flag."""
    state = await redis_store.get_container_state(slug)
    read_only = await redis_store.is_readonly(slug)

    if not state:
        return {
            "slug": slug,
            "status": "stopped",
            "read_only": read_only,
            "node_id": None,
            "container_name": None,
            "started_at": None,
        }

    return {
        "slug": slug,
        "status": state.get("status", "unknown"),
        "read_only": read_only,
        "node_id": state.get("node_id"),
        "container_name": state.get("container_name"),
        "started_at": state.get("started_at"),
    }

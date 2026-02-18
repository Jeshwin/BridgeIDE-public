"""Container management service using Docker SDK."""

import asyncio
from typing import Optional, Tuple, Any
import docker
from docker.models.containers import Container
from docker.errors import DockerException, NotFound, APIError

from racketeer.models.project import Project, ProjectRegistry
from racketeer.utils.logger import get_logger

logger = get_logger(__name__)


class ContainerService:
    """Service for managing Docker containers."""

    def __init__(self, docker_socket: str, project_registry: ProjectRegistry):
        """
        Initialize container service.

        Args:
            docker_socket: Docker socket path
            project_registry: Project registry instance
        """
        self.docker_socket = docker_socket
        self.project_registry = project_registry

        try:
            # Initialize Docker client
            if docker_socket.startswith("unix://"):
                self.client = docker.DockerClient(base_url=docker_socket)
            else:
                self.client = docker.from_env()

            # Test connection
            self.client.ping()
            logger.info(f"Docker client initialized successfully: {docker_socket}")
        except DockerException as e:
            logger.error(f"Failed to initialize Docker client: {e}")
            raise

    def _get_container(self, project: Project) -> Optional[Container]:
        """
        Get container instance for project.

        Args:
            project: Project instance

        Returns:
            Container instance or None if not found
        """
        try:
            return self.client.containers.get(project.container_name)
        except NotFound:
            logger.debug(f"Container not found: {project.container_name}")
            return None
        except DockerException as e:
            logger.error(f"Error getting container {project.container_name}: {e}")
            return None

    async def is_running(self, project_name: str) -> bool:
        """
        Check if project container is running.

        Args:
            project_name: Project name

        Returns:
            True if container is running, False otherwise
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            logger.warning(f"Project not found: {project_name}")
            return False

        container = self._get_container(project)
        if not container:
            return False

        # Reload to get fresh status
        container.reload()
        return container.status == "running"

    async def start_container(self, project_name: str) -> bool:
        """
        Start project container (create if doesn't exist).

        Args:
            project_name: Project name

        Returns:
            True if successful, False otherwise
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            logger.error(f"Project not found: {project_name}")
            return False

        try:
            container = self._get_container(project)

            if container:
                # Container exists, check status
                container.reload()
                if container.status == "running":
                    logger.info(f"Container already running: {project.container_name}")
                    return True
                elif container.status in ["created", "exited", "paused"]:
                    # Start existing container
                    logger.info(f"Starting container: {project.container_name}")
                    container.start()
                    # Wait briefly for container to start
                    await asyncio.sleep(0.5)
                    return True
                else:
                    logger.warning(f"Container in unexpected state: {container.status}")
                    return False
            else:
                # Container doesn't exist - this shouldn't happen in our setup
                # but we'll log it
                logger.error(
                    f"Container {project.container_name} not found. "
                    "Please ensure containers are defined in docker-compose.yml"
                )
                return False

        except APIError as e:
            logger.error(f"Docker API error starting container {project.container_name}: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error starting container {project.container_name}: {e}")
            return False

    async def stop_container(self, project_name: str, timeout: int = 10) -> bool:
        """
        Stop project container.

        Args:
            project_name: Project name
            timeout: Timeout in seconds before killing container

        Returns:
            True if successful, False otherwise
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            logger.error(f"Project not found: {project_name}")
            return False

        try:
            container = self._get_container(project)
            if not container:
                logger.info(f"Container not found (already stopped?): {project.container_name}")
                return True

            container.reload()
            if container.status == "running":
                logger.info(f"Stopping container: {project.container_name}")
                container.stop(timeout=timeout)
                return True
            else:
                logger.info(f"Container not running: {project.container_name} (status: {container.status})")
                return True

        except APIError as e:
            logger.error(f"Docker API error stopping container {project.container_name}: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error stopping container {project.container_name}: {e}")
            return False

    async def exec_command(
        self,
        project_name: str,
        command: str | list[str],
        workdir: Optional[str] = None,
        user: Optional[str] = None,
    ) -> Tuple[int, str, str]:
        """
        Execute command in container.

        Args:
            project_name: Project name
            command: Command to execute (string or list)
            workdir: Working directory (uses project default if not specified)
            user: User to run as (uses container default if not specified)

        Returns:
            Tuple of (exit_code, stdout, stderr)
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            return (1, "", f"Project not found: {project_name}")

        # Ensure container is running
        if not await self.is_running(project_name):
            success = await self.start_container(project_name)
            if not success:
                return (1, "", f"Failed to start container for project: {project_name}")

        container = self._get_container(project)
        if not container:
            return (1, "", f"Container not found: {project.container_name}")

        try:
            # Execute command
            exec_result = container.exec_run(
                command,
                workdir=workdir or project.working_dir,
                user=user,
                demux=True,  # Separate stdout and stderr
            )

            exit_code = exec_result.exit_code
            stdout_bytes, stderr_bytes = exec_result.output

            stdout = stdout_bytes.decode('utf-8') if stdout_bytes else ""
            stderr = stderr_bytes.decode('utf-8') if stderr_bytes else ""

            return (exit_code, stdout, stderr)

        except APIError as e:
            logger.error(f"Docker API error executing command in {project.container_name}: {e}")
            return (1, "", str(e))
        except Exception as e:
            logger.error(f"Unexpected error executing command in {project.container_name}: {e}")
            return (1, "", str(e))

    async def exec_interactive(
        self,
        project_name: str,
        command: str | list[str],
        workdir: Optional[str] = None,
        environment: Optional[dict] = None,
    ) -> Optional[dict[str, Any]]:
        """
        Create interactive exec instance (for PTY sessions).

        Args:
            project_name: Project name
            command: Command to execute
            workdir: Working directory
            environment: Environment variables

        Returns:
            Dictionary with exec_id and socket, or None on error
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            logger.error(f"Project not found: {project_name}")
            return None

        # Ensure container is running
        if not await self.is_running(project_name):
            success = await self.start_container(project_name)
            if not success:
                logger.error(f"Failed to start container for project: {project_name}")
                return None

        container = self._get_container(project)
        if not container:
            logger.error(f"Container not found: {project.container_name}")
            return None

        try:
            # Create exec instance with PTY
            exec_instance = self.client.api.exec_create(
                container.id,
                command,
                stdin=True,
                tty=True,
                workdir=workdir or project.working_dir,
                environment=environment or {},
            )

            exec_id = exec_instance['Id']

            # Start exec and get socket
            exec_socket = self.client.api.exec_start(
                exec_id,
                socket=True,
                tty=True,
            )

            # Remove the default socket timeout so idle shells don't look like exits
            exec_socket._sock.settimeout(None)

            logger.info(f"Created interactive exec session: {exec_id[:12]}")

            return {
                'exec_id': exec_id,
                'socket': exec_socket,
                'container': container,
            }

        except APIError as e:
            logger.error(f"Docker API error creating interactive exec: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error creating interactive exec: {e}")
            return None

    async def resize_exec(self, exec_id: str, height: int, width: int) -> bool:
        """
        Resize exec TTY.

        Args:
            exec_id: Exec instance ID
            height: Terminal height (rows)
            width: Terminal width (columns)

        Returns:
            True if successful, False otherwise
        """
        try:
            self.client.api.exec_resize(exec_id, height=height, width=width)
            logger.debug(f"Resized exec {exec_id[:12]} to {height}x{width}")
            return True
        except APIError as e:
            logger.error(f"Error resizing exec {exec_id[:12]}: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error resizing exec {exec_id[:12]}: {e}")
            return False

    def get_container_status(self, project_name: str) -> Optional[str]:
        """
        Get container status.

        Args:
            project_name: Project name

        Returns:
            Container status string or None
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            return None

        container = self._get_container(project)
        if not container:
            return None

        container.reload()
        return container.status

    def close(self):
        """Close Docker client."""
        if self.client:
            self.client.close()
            logger.info("Docker client closed")

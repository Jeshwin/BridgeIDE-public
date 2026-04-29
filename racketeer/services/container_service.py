"""Container management service using Docker SDK."""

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

        container = self._get_container(project)
        if not container:
            return (1, "", f"Container not found: {project.container_name}")

        # Verify the container is actually running before exec
        container.reload()
        if container.status != "running":
            return (1, "", f"Container not running: {project.container_name} (status: {container.status})")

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
        user: Optional[str] = None,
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

        container = self._get_container(project)
        if not container:
            logger.error(f"Container not found: {project.container_name}")
            return None

        # Verify the container is actually running before exec
        container.reload()
        if container.status != "running":
            logger.error(
                f"Container not running: {project.container_name} (status: {container.status})"
            )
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
                user=user or "",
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

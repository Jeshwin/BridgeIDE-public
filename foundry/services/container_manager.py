"""Container management service for Foundry.

Handles creation and deletion of sandboxed project containers.
Each project gets its own dedicated Docker network to ensure
multi-tenant isolation — containers on different networks cannot
communicate with each other or with infrastructure services.
"""

import asyncio
import logging
from typing import Optional

import docker
import docker.errors

logger = logging.getLogger(__name__)


class ContainerManager:
    """Creates and destroys sandboxed project containers via the Docker SDK."""

    def __init__(self, docker_socket: str):
        try:
            self.client = docker.DockerClient(base_url=docker_socket)
            self.client.ping()
            logger.info(f"ContainerManager initialized: {docker_socket}")
        except docker.errors.DockerException as e:
            logger.error(f"Failed to connect to Docker daemon: {e}")
            raise

    def _network_name(self, project_id: str) -> str:
        return f"project-{project_id[:8]}-net"

    def _container_name(self, project_id: str) -> str:
        return f"project-{project_id[:8]}"

    def _volume_name(self, project_id: str) -> str:
        return f"project-{project_id[:8]}-workspace"

    async def create_project_container(
        self,
        project_id: str,
        template_image: str,
        mem_limit: str = "512m",
        cpu_quota: int = 50000,
    ) -> Optional[str]:
        """
        Create an isolated container for a project.

        Creates a dedicated Docker bridge network and a named Docker volume for
        the container. The named volume is seeded from the image's /workspace/
        content on first use (Docker's built-in volume initialisation behaviour),
        so starter files defined in the environment image appear automatically.
        Subsequent container starts reuse the same volume, preserving student edits.

        Args:
            project_id: UUID of the project (first 8 chars used for naming)
            template_image: Docker image to use (must exist locally or in registry)
            mem_limit: Memory limit (default 512m)
            cpu_quota: CPU quota in microseconds per 100ms period (default 50000 = 50%)

        Returns:
            Container ID on success, None on failure
        """
        network_name = self._network_name(project_id)
        container_name = self._container_name(project_id)
        volume_name = self._volume_name(project_id)

        try:
            # 1. Create a dedicated per-project network.
            #    No other containers join this network, so DNS-based discovery
            #    between projects is impossible. No 'internal' flag so the
            #    container retains outbound internet access.
            network = self.client.networks.create(
                name=network_name,
                driver="bridge",
                labels={
                    "bridgeide.project_id": project_id,
                    "bridgeide.managed": "true",
                },
            )
            logger.info(f"Created network {network_name} for project {project_id[:8]}")

            # 2. Create the container with a named volume at /workspace.
            #    Docker seeds the named volume from the image's /workspace/ content
            #    on first use, making starter files available to the student without
            #    any host-side file copying.
            container = self.client.containers.create(
                image=template_image,
                name=container_name,
                detach=True,
                tty=True,
                stdin_open=True,
                working_dir="/workspace",
                volumes={volume_name: {"bind": "/workspace", "mode": "rw"}},
                mem_limit=mem_limit,
                cpu_quota=cpu_quota,
                network=network_name,
                security_opt=["no-new-privileges:true"],
                cap_drop=["ALL"],
                cap_add=[
                    "DAC_OVERRIDE",
                    "DAC_READ_SEARCH",
                    "CHOWN",
                    "FOWNER",
                    "FSETID",
                ],
                labels={
                    "bridgeide.project_id": project_id,
                    "bridgeide.managed": "true",
                    "bridgeide.network": network_name,
                },
            )

            logger.info(
                f"Created container {container_name} (id={container.id[:12] if container.id else -1}) "
                f"on network {network_name} with volume {volume_name}"
            )
            return container.id

        except docker.errors.ImageNotFound:
            logger.error(f"Template image not found: {template_image}")
            await self._cleanup_network(network_name)
            return None
        except docker.errors.APIError as e:
            logger.error(
                f"Docker API error creating container for project {project_id[:8]}: {e}"
            )
            await self._cleanup_network(network_name)
            return None
        except Exception as e:
            logger.error(
                f"Unexpected error creating container for project {project_id[:8]}: {e}"
            )
            await self._cleanup_network(network_name)
            return None

    async def start_project_container(self, project_id: str) -> bool:
        """Start a stopped project container."""
        container_name = self._container_name(project_id)
        try:
            container = self.client.containers.get(container_name)
            container.reload()
            if container.status != "running":
                container.start()
                await asyncio.sleep(0.5)
            return True
        except docker.errors.NotFound:
            logger.error(f"Container not found: {container_name}")
            return False
        except docker.errors.APIError as e:
            logger.error(f"Error starting container {container_name}: {e}")
            return False

    async def stop_project_container(self, project_id: str, timeout: int = 10) -> bool:
        """Stop a running project container."""
        container_name = self._container_name(project_id)
        try:
            container = self.client.containers.get(container_name)
            container.reload()
            if container.status == "running":
                container.stop(timeout=timeout)
            return True
        except docker.errors.NotFound:
            return True  # Already gone
        except docker.errors.APIError as e:
            logger.error(f"Error stopping container {container_name}: {e}")
            return False

    async def delete_project_container(self, project_id: str) -> bool:
        """
        Stop and remove a project container, its dedicated network, and its workspace volume.

        Returns True if cleanup succeeded (or resources were already absent).
        """
        container_name = self._container_name(project_id)
        network_name = self._network_name(project_id)
        volume_name = self._volume_name(project_id)
        success = True

        # Stop and remove container
        try:
            container = self.client.containers.get(container_name)
            container.reload()
            if container.status == "running":
                container.stop(timeout=10)
            container.remove()
            logger.info(f"Removed container {container_name}")
        except docker.errors.NotFound:
            pass  # Already removed
        except docker.errors.APIError as e:
            logger.error(f"Error removing container {container_name}: {e}")
            success = False

        # Remove the dedicated network
        await self._cleanup_network(network_name)

        # Remove the workspace volume
        try:
            volume = self.client.volumes.get(volume_name)
            volume.remove()
            logger.info(f"Removed volume {volume_name}")
        except docker.errors.NotFound:
            pass
        except docker.errors.APIError as e:
            logger.warning(f"Could not remove volume {volume_name}: {e}")

        return success

    async def _cleanup_network(self, network_name: str):
        """Remove a Docker network, ignoring not-found errors."""
        try:
            network = self.client.networks.get(network_name)
            network.remove()
            logger.info(f"Removed network {network_name}")
        except docker.errors.NotFound:
            pass
        except docker.errors.APIError as e:
            logger.warning(f"Could not remove network {network_name}: {e}")

    def close(self):
        """Close Docker client connection."""
        if self.client:
            self.client.close()

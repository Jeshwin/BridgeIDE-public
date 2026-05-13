"""File operations service via Docker exec."""

import base64
from pathlib import Path
from typing import Optional, Dict, Any

from racketeer.services.container_service import ContainerService
from racketeer.models.project import ProjectRegistry
from racketeer.utils.logger import get_logger

logger = get_logger(__name__)


class FileService:
    """Service for file operations in containers."""

    def __init__(
        self, container_service: ContainerService, project_registry: ProjectRegistry
    ):
        """
        Initialize file service.

        Args:
            container_service: Container service instance
            project_registry: Project registry instance
        """
        self.container_service = container_service
        self.project_registry = project_registry

    def _normalize_path(self, file_path: str) -> str:
        """
        Normalize file path (remove leading slash if present).

        Args:
            file_path: File path

        Returns:
            Normalized path
        """
        return file_path.lstrip("/")

    async def read_file(self, project_name: str, file_path: str, exec_user: str = "runner") -> Dict[str, Any]:
        """
        Read file contents.

        Args:
            project_name: Project name
            file_path: File path relative to project root

        Returns:
            Dictionary with success status and data/error
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            return {"success": False, "error": f"Project not found: {project_name}"}

        normalized_path = self._normalize_path(file_path)
        full_path = f"{project.working_dir}/{normalized_path}"

        # Use cat to read file
        exit_code, stdout, stderr = await self.container_service.exec_command(
            project_name,
            f'cat "{full_path}"',
            user=exec_user,
        )

        if exit_code == 0:
            logger.debug(f"Read file: {project_name}:{file_path}")
            return {"success": True, "data": stdout}
        else:
            error_msg = stderr or "Failed to read file"
            logger.error(f"Error reading file {project_name}:{file_path}: {error_msg}")
            return {"success": False, "error": error_msg}

    async def write_file(
        self, project_name: str, file_path: str, content: str, exec_user: str = "runner"
    ) -> Dict[str, Any]:
        """
        Write file contents.

        Args:
            project_name: Project name
            file_path: File path relative to project root
            content: File content to write

        Returns:
            Dictionary with success status and error if applicable
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            return {"success": False, "error": f"Project not found: {project_name}"}

        normalized_path = self._normalize_path(file_path)
        full_path = f"{project.working_dir}/{normalized_path}"

        # Encode content as base64 to handle special characters and newlines safely
        content_b64 = base64.b64encode(content.encode("utf-8")).decode("ascii")

        # Use base64 decode to write file
        command = f"echo '{content_b64}' | base64 -d > {full_path}"

        exit_code, stdout, stderr = await self.container_service.exec_command(
            project_name,
            ["sh", "-c", command],
            user=exec_user,
        )

        if exit_code == 0:
            logger.debug(f"Wrote file: {project_name}:{file_path}")
            return {"success": True}
        else:
            error_msg = stderr or "Failed to write file"
            logger.error(f"Error writing file {project_name}:{file_path}: {error_msg}")
            return {"success": False, "error": error_msg}

    async def get_project_structure(self, project_name: str, exec_user: str = "runner") -> Dict[str, Any]:
        """
        Get project directory structure.

        Args:
            project_name: Project name

        Returns:
            Dictionary with success status and structure data
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            return {"success": False, "error": f"Project not found: {project_name}"}

        # Use find to list all files and directories
        # Output format: path relative to working_dir
        command = f'cd {project.working_dir} && find . -printf "%y\\t%p\\n"'

        exit_code, stdout, stderr = await self.container_service.exec_command(
            project_name,
            ["sh", "-c", command],
            user=exec_user,
        )

        if exit_code == 0:
            # Parse output into list of paths
            paths = [line for line in stdout.strip().split("\n") if line]
            logger.debug(
                f"Retrieved project structure for {project_name}: {len(paths)} items"
            )
            return {"success": True, "data": paths}
        else:
            error_msg = stderr or "Failed to get project structure"
            logger.error(
                f"Error getting project structure for {project_name}: {error_msg}"
            )
            return {"success": False, "error": error_msg}

    async def create_item(
        self, project_name: str, item_path: str, is_directory: bool, exec_user: str = "runner"
    ) -> Dict[str, Any]:
        """
        Create file or directory.

        Args:
            project_name: Project name
            item_path: Item path relative to project root
            is_directory: True for directory, False for file

        Returns:
            Dictionary with success status, updated structure, and error if applicable
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            return {"success": False, "error": f"Project not found: {project_name}"}

        normalized_path = self._normalize_path(item_path)
        full_path = f"{project.working_dir}/{normalized_path}"

        if is_directory:
            command = f"mkdir -p {full_path}"
        else:
            # Create parent directory if needed, then touch file
            command = f"mkdir -p $(dirname {full_path}) && touch {full_path}"

        exit_code, stdout, stderr = await self.container_service.exec_command(
            project_name,
            ["sh", "-c", command],
            user=exec_user,
        )

        if exit_code == 0:
            logger.info(
                f"Created {'directory' if is_directory else 'file'}: {project_name}:{item_path}"
            )
            # Get updated structure
            structure_result = await self.get_project_structure(project_name)
            return {"success": True, "structure": structure_result.get("data", [])}
        else:
            error_msg = stderr or "Failed to create item"
            logger.error(f"Error creating item {project_name}:{item_path}: {error_msg}")
            return {"success": False, "error": error_msg}

    async def move_item(
        self, project_name: str, source_path: str, dest_path: str, exec_user: str = "runner"
    ) -> Dict[str, Any]:
        """
        Move/rename file or directory.

        Args:
            project_name: Project name
            source_path: Source path relative to project root
            dest_path: Destination path relative to project root

        Returns:
            Dictionary with success status, updated structure, and error if applicable
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            return {"success": False, "error": f"Project not found: {project_name}"}

        normalized_source = self._normalize_path(source_path)
        normalized_dest = self._normalize_path(dest_path)
        full_source = f"{project.working_dir}/{normalized_source}"
        full_dest = f"{project.working_dir}/{normalized_dest}"

        # Create parent directory of destination if needed
        command = f"mkdir -p $(dirname {full_dest}) && mv {full_source} {full_dest}"

        exit_code, stdout, stderr = await self.container_service.exec_command(
            project_name,
            ["sh", "-c", command],
            user=exec_user,
        )

        if exit_code == 0:
            logger.info(f"Moved item: {project_name}:{source_path} -> {dest_path}")
            # Get updated structure
            structure_result = await self.get_project_structure(project_name, exec_user)
            return {"success": True, "structure": structure_result.get("data", [])}
        else:
            error_msg = stderr or "Failed to move item"
            logger.error(f"Error moving item {project_name}:{source_path}: {error_msg}")
            return {"success": False, "error": error_msg}

    async def delete_item(self, project_name: str, item_path: str, exec_user: str = "runner") -> Dict[str, Any]:
        """
        Delete file or directory.

        Args:
            project_name: Project name
            item_path: Item path relative to project root

        Returns:
            Dictionary with success status, updated structure, and error if applicable
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            return {"success": False, "error": f"Project not found: {project_name}"}

        normalized_path = self._normalize_path(item_path)
        full_path = f"{project.working_dir}/{normalized_path}"

        # Use rm -rf to delete files or directories
        command = f"rm -rf {full_path}"

        exit_code, stdout, stderr = await self.container_service.exec_command(
            project_name,
            ["sh", "-c", command],
            user=exec_user,
        )

        if exit_code == 0:
            logger.info(f"Deleted item: {project_name}:{item_path}")
            # Get updated structure
            structure_result = await self.get_project_structure(project_name, exec_user)
            return {"success": True, "structure": structure_result.get("data", [])}
        else:
            error_msg = stderr or "Failed to delete item"
            logger.error(f"Error deleting item {project_name}:{item_path}: {error_msg}")
            return {"success": False, "error": error_msg}

    async def duplicate_item(
        self, project_name: str, source_path: str, dest_path: str, exec_user: str = "runner"
    ) -> Dict[str, Any]:
        """
        Duplicate file or directory.

        Args:
            project_name: Project name
            source_path: Source path relative to project root
            dest_path: Destination path relative to project root

        Returns:
            Dictionary with success status, updated structure, and error if applicable
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            return {"success": False, "error": f"Project not found: {project_name}"}

        normalized_source = self._normalize_path(source_path)
        normalized_dest = self._normalize_path(dest_path)
        full_source = f"{project.working_dir}/{normalized_source}"
        full_dest = f"{project.working_dir}/{normalized_dest}"

        # Use cp -R to copy files or directories recursively
        command = f"mkdir -p $(dirname {full_dest}) && cp -R {full_source} {full_dest}"

        exit_code, stdout, stderr = await self.container_service.exec_command(
            project_name,
            ["sh", "-c", command],
            user=exec_user,
        )

        if exit_code == 0:
            logger.info(f"Duplicated item: {project_name}:{source_path} -> {dest_path}")
            # Get updated structure
            structure_result = await self.get_project_structure(project_name, exec_user)
            return {"success": True, "structure": structure_result.get("data", [])}
        else:
            error_msg = stderr or "Failed to duplicate item"
            logger.error(
                f"Error duplicating item {project_name}:{source_path}: {error_msg}"
            )
            return {"success": False, "error": error_msg}

    async def search_in_files(
        self, project_name: str, query: str
    ) -> Dict[str, Any]:
        """
        Search for a text pattern in all files under the project working dir.

        Returns:
            Dictionary with success status and list of {file, line, text} matches
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            return {"success": False, "error": f"Project not found: {project_name}"}

        import shlex
        safe_query = shlex.quote(query)
        command = f"grep -rn {safe_query} {project.working_dir} 2>/dev/null || true"

        exit_code, stdout, stderr = await self.container_service.exec_command(
            project_name,
            ["sh", "-c", command],
            user="runner",
        )

        results = []
        for line in stdout.strip().split("\n"):
            if not line:
                continue
            parts = line.split(":", 2)
            if len(parts) == 3:
                file_path = parts[0].replace(project.working_dir + "/", "", 1)
                try:
                    results.append(
                        {"file": file_path, "line": int(parts[1]), "text": parts[2]}
                    )
                except ValueError:
                    pass

        return {"success": True, "data": results}

    async def get_duplicate_name(
        self, project_name: str, original_path: str
    ) -> Optional[str]:
        """
        Generate a unique name for duplicated item.

        Args:
            project_name: Project name
            original_path: Original item path

        Returns:
            New unique path or None on error
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            return None

        # Get directory and filename
        path_obj = Path(original_path)
        directory = str(path_obj.parent) if path_obj.parent != Path(".") else ""
        name = path_obj.stem
        extension = path_obj.suffix

        # Try copy, copy 2, copy 3, etc.
        for i in range(1, 100):
            if i == 1:
                new_name = f"{name} copy{extension}"
            else:
                new_name = f"{name} copy {i}{extension}"

            if directory:
                new_path = f"{directory}/{new_name}"
            else:
                new_path = new_name

            # Check if path exists
            normalized_path = self._normalize_path(new_path)
            full_path = f"{project.working_dir}/{normalized_path}"

            exit_code, _, _ = await self.container_service.exec_command(
                project_name,
                ["test", "-e", full_path],
            )

            # exit_code 0 means file exists, 1 means it doesn't
            if exit_code != 0:
                return new_path

        # Fallback - shouldn't happen
        return f"{original_path}.copy"

"""Project data models."""

import json
from pathlib import Path
from typing import Dict, Optional

from pydantic import BaseModel, Field


class Project(BaseModel):
    """Project configuration model."""

    name: str = Field(..., description="Project name/identifier")
    container_name: str = Field(..., description="Docker container name")
    working_dir: str = Field(default="/workspace", description="Working directory inside container")
    image: str = Field(..., description="Docker image name")

    class Config:
        frozen = True  # Make immutable


class ProjectRegistry:
    """Registry for managing project configurations."""

    def __init__(self, config_path: str):
        """
        Initialize project registry.

        Args:
            config_path: Path to projects.json configuration file
        """
        self.config_path = Path(config_path)
        self._projects: Dict[str, Project] = {}
        self._load_projects()

    def _load_projects(self) -> None:
        """Load projects from configuration file."""
        if not self.config_path.exists():
            raise FileNotFoundError(f"Projects configuration not found: {self.config_path}")

        with open(self.config_path, 'r') as f:
            projects_data = json.load(f)

        for project_name, project_config in projects_data.items():
            self._projects[project_name] = Project(
                name=project_name,
                **project_config
            )

    def get_project(self, name: str) -> Optional[Project]:
        """
        Get project by name.

        Args:
            name: Project name

        Returns:
            Project instance or None if not found
        """
        return self._projects.get(name)

    def project_exists(self, name: str) -> bool:
        """
        Check if project exists.

        Args:
            name: Project name

        Returns:
            True if project exists, False otherwise
        """
        return name in self._projects

    def list_projects(self) -> list[str]:
        """
        Get list of all project names.

        Returns:
            List of project names
        """
        return list(self._projects.keys())

    def register_project(self, name: str, project: Project) -> None:
        """
        Register a dynamically-created project at runtime.

        Args:
            name: Project name/slug
            project: Project instance
        """
        self._projects[name] = project

    def get_all_projects(self) -> Dict[str, Project]:
        """
        Get all projects.

        Returns:
            Dictionary of project name to Project instance
        """
        return self._projects.copy()

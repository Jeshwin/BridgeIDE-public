"""Foundry image builder — generates Dockerfiles and builds Docker images for environments."""

import io
import logging
import os
import tarfile
from pathlib import Path

import docker
import docker.errors

from db.db import update_environment_build_status

logger = logging.getLogger(__name__)

# Base images per language/version
_BASE_IMAGES: dict[str, dict[str, str]] = {
    "python": {
        "3.12": "python:3.12-slim",
        "3.11": "python:3.11-slim",
        "3.10": "python:3.10-slim",
        "3.9": "python:3.9-slim",
    },
    "nodejs": {
        "22": "node:22-slim",
        "20": "node:20-slim",
        "18": "node:18-slim",
    },
    "c": {
        "C17": "gcc:14-bookworm",
        "C11": "gcc:14-bookworm",
        "C99": "gcc:14-bookworm",
    },
    "cpp": {
        "C++23": "gcc:14-bookworm",
        "C++20": "gcc:14-bookworm",
        "C++17": "gcc:14-bookworm",
    },
    "java": {
        "21": "eclipse-temurin:21-jdk-alpine",
        "17": "eclipse-temurin:17-jdk-alpine",
        "11": "eclipse-temurin:11-jdk-alpine",
    },
    "r": {
        "4.4": "r-base:4.4",
        "4.3": "r-base:4.3",
        "4.2": "r-base:4.2",
    },
}


def _package_install_lines(language: str, packages: list[dict]) -> list[str]:
    """Return RUN lines for package installation, one line per language."""
    if not packages:
        return []

    names_versions = [
        (p.get("name", ""), p.get("version", "latest"))
        for p in packages
        if p.get("name")
    ]
    if not names_versions:
        return []

    if language == "python":
        specs = " ".join(
            f"{name}=={ver}" if ver and ver != "latest" else name
            for name, ver in names_versions
        )
        return [f"RUN pip install --no-cache-dir {specs}"]

    if language == "nodejs":
        specs = " ".join(
            f"{name}@{ver}" if ver and ver != "latest" else name
            for name, ver in names_versions
        )
        return [f"RUN npm install -g {specs}"]

    if language in ("c", "cpp"):
        pkgs = " ".join(name for name, _ in names_versions)
        return [
            f"RUN apt-get update && apt-get install -y --no-install-recommends {pkgs} "
            f"&& rm -rf /var/lib/apt/lists/*"
        ]

    if language == "r":
        pkg_list = ", ".join(f"'{name}'" for name, _ in names_versions)
        return [
            f"RUN Rscript -e \"install.packages(c({pkg_list}), repos='https://cloud.r-project.org')\""
        ]

    if language == "java":
        logger.warning(
            "Java package installs require pom.xml — skipping %d package(s)",
            len(names_versions),
        )
        return []

    return []


def _mkdir_lines(file_structure: list[dict]) -> list[str]:
    """Return a single RUN mkdir line for any folders in file_structure."""
    dirs = [
        e["name"] for e in file_structure if e.get("type") == "folder" and e.get("name")
    ]
    if not dirs:
        return []
    dir_args = " ".join(f"/workspace/{d}" for d in dirs)
    return [f"RUN mkdir -p {dir_args}"]


def _generate_dockerfile(
    language: str,
    language_version: str,
    packages: list[dict],
    file_structure: list[dict],
    scripts: dict,
    bridge_phases: list[str],
    has_workspace_files: bool,
) -> str:
    """Build the Dockerfile string for an environment."""
    base_image = _BASE_IMAGES.get(language, {}).get(language_version)
    if not base_image:
        raise ValueError(f"Unsupported language/version: {language} {language_version}")

    lines: list[str] = [
        f"FROM {base_image}",
        "WORKDIR /workspace",
    ]

    # Package installs
    lines.extend(_package_install_lines(language, packages))

    # Copy workspace starter files into /workspace inside the image. Project containers
    # mount a named Docker volume at /workspace; Docker seeds that volume from the image
    # on first use, so these files appear automatically in the student's workspace.
    if has_workspace_files:
        lines.append("COPY workspace/ /workspace/")
    else:
        # Create empty workspace directories from file_structure metadata
        lines.extend(_mkdir_lines(file_structure))

    # Copy bridge script folders (inaccessible to students at /workspace)
    for phase in ("run", "build", "test"):
        if phase in bridge_phases:
            lines.append(f"COPY bridge/{phase}/ /bridge/{phase}/")

    # chmod entrypoints
    chmod_targets = []
    for phase in ("run", "build", "test"):
        entry = scripts.get(phase, {})
        if (
            isinstance(entry, dict)
            and entry.get("entrypoint")
            and phase in bridge_phases
        ):
            chmod_targets.append(f"/bridge/{phase}/{entry['entrypoint']}")
    if chmod_targets:
        lines.append(f"RUN chmod +x {' '.join(chmod_targets)}")

    # ENV vars for entrypoints
    for phase in ("run", "build", "test"):
        entry = scripts.get(phase, {})
        if (
            isinstance(entry, dict)
            and entry.get("entrypoint")
            and phase in bridge_phases
        ):
            env_key = f"BRIDGE_{phase.upper()}_ENTRYPOINT"
            lines.append(f'ENV {env_key}="/bridge/{phase}/{entry["entrypoint"]}"')

    lines.append('CMD ["bash"]')
    return "\n".join(lines) + "\n"


def _build_tar_context(
    dockerfile_content: str,
    bridge_base: Path,
    bridge_phases: list[str],
    workspace_dir: Path | None = None,
) -> io.BytesIO:
    """Pack Dockerfile + workspace + bridge script files into an in-memory tar."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        # Add Dockerfile
        df_bytes = dockerfile_content.encode()
        df_info = tarfile.TarInfo(name="Dockerfile")
        df_info.size = len(df_bytes)
        tar.addfile(df_info, io.BytesIO(df_bytes))

        # Add workspace starter files as workspace/{relative_path}
        if workspace_dir and workspace_dir.is_dir():
            for root, _, files in os.walk(workspace_dir):
                for fname in files:
                    abs_path = Path(root) / fname
                    rel_path = abs_path.relative_to(
                        workspace_dir.parent
                    )  # workspace/...
                    tar.add(abs_path, arcname=str(rel_path))

        # Add bridge files for each phase as bridge/{phase}/{relative_path}
        for phase in bridge_phases:
            phase_dir = bridge_base / phase
            if not phase_dir.is_dir():
                continue
            for root, _, files in os.walk(phase_dir):
                for fname in files:
                    abs_path = Path(root) / fname
                    rel_path = abs_path.relative_to(
                        bridge_base.parent
                    )  # bridge/phase/...
                    tar.add(abs_path, arcname=str(rel_path))

    buf.seek(0)
    return buf


class ImageBuilder:
    """Generates Dockerfiles and builds Docker images for BridgeIDE environments."""

    def __init__(self, docker_socket: str, environments_base_path: str):
        self.environments_base_path = Path(environments_base_path)
        self.client = docker.DockerClient(base_url=docker_socket)
        self.client.ping()
        logger.info("ImageBuilder initialized: %s", docker_socket)

    def _sync_build(self, tar_context: io.BytesIO, image_tag: str) -> None:
        """Blocking Docker image build. Raises on error."""
        log_gen = self.client.images.build(
            fileobj=tar_context,
            custom_context=True,
            tag=image_tag,
            rm=True,
            pull=True,
            # decode=True,
        )
        for chunk in log_gen[1]:
            if "error" in chunk:  # type: ignore
                raise RuntimeError(f"Docker build error: {chunk['error']}")  # type: ignore
            if "stream" in chunk:  # type: ignore
                logger.debug("docker build: %s", chunk["stream"].rstrip())  # type: ignore

    async def build_environment_image(
        self,
        pool,
        environment_id: str,
        language: str,
        language_version: str,
        packages: list[dict],
        file_structure: list[dict],
        scripts: dict,
    ) -> None:
        """Async wrapper: generates Dockerfile, builds image, updates DB status."""
        import asyncio

        image_tag = f"bridgeide-env-{environment_id}:latest"
        env_base = self.environments_base_path / environment_id
        bridge_base = env_base / "bridge"
        workspace_dir = env_base / "workspace"

        # Which bridge phases have files on disk?
        bridge_phases = [
            phase
            for phase in ("run", "build", "test")
            if (bridge_base / phase).is_dir()
        ]
        has_workspace_files = workspace_dir.is_dir() and any(workspace_dir.iterdir())

        await update_environment_build_status(pool, environment_id, "building")

        try:
            dockerfile = _generate_dockerfile(
                language,
                language_version,
                packages,
                file_structure,
                scripts,
                bridge_phases,
                has_workspace_files,
            )
            tar_context = _build_tar_context(
                dockerfile,
                bridge_base,
                bridge_phases,
                workspace_dir if has_workspace_files else None,
            )

            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._sync_build, tar_context, image_tag)

            await update_environment_build_status(
                pool, environment_id, "ready", docker_image=image_tag
            )
            logger.info("Built image %s for environment %s", image_tag, environment_id)

        except (ValueError, RuntimeError, docker.errors.BuildError, Exception) as exc:
            logger.error(
                "Image build failed for environment %s: %s", environment_id, exc
            )
            await update_environment_build_status(pool, environment_id, "failed")

    def close(self) -> None:
        self.client.close()

"""
Unit tests for the BridgeIDE Foundry project/environment management service.

Covers:
  - Real (runnable) tests for pure functions in image_builder.py
    (_package_install_lines, _mkdir_lines, _generate_dockerfile)
  - Real tests for bearer-token extraction (_bearer_token)
  - Commented pseudo-code tests for route handlers and Docker-dependent code
"""

import os
import sys

# ---------------------------------------------------------------------------
# 1. Seed environment variables BEFORE any foundry module is imported,
#    because config.py validates them via Pydantic at module scope.
# ---------------------------------------------------------------------------
os.environ.setdefault("FOUNDRY_DATABASE_URL", "postgresql://localhost/test")
os.environ.setdefault("FOUNDRY_HOST", "0.0.0.0")
os.environ.setdefault("FOUNDRY_PORT", "3335")
os.environ.setdefault("FOUNDRY_CORS_ORIGINS", "*")
os.environ.setdefault("FOUNDRY_DOCKER_SOCKET", "unix:///var/run/docker.sock")
os.environ.setdefault("FOUNDRY_ENVIRONMENTS_PATH", "/tmp/test-environments")
os.environ.setdefault("DOORMAN_SECRET_KEY", "super-secret-test-key-for-jwt-1234")
os.environ.setdefault("DOORMAN_JWT_ALGORITHM", "HS256")

# ---------------------------------------------------------------------------
# 2. Put the foundry package root on sys.path so bare imports resolve.
# ---------------------------------------------------------------------------
_foundry_root = os.path.join(os.path.dirname(__file__), os.pardir, "foundry")
if os.path.abspath(_foundry_root) not in sys.path:
    sys.path.insert(0, os.path.abspath(_foundry_root))

# ---------------------------------------------------------------------------
# 3. Stub out the db module so image_builder.py can be imported without a database.
# ---------------------------------------------------------------------------
from types import SimpleNamespace  # noqa: E402

sys.modules.setdefault("db", SimpleNamespace())
sys.modules.setdefault("db.db", SimpleNamespace(
    update_environment_build_status=None,
    create_environment=None,
    get_environment=None,
    list_environments=None,
    upsert_assignment_environment=None,
    get_assignment_environment=None,
    get_project_for_user=None,
    get_project_for_group=None,
    create_project=None,
    update_project_status=None,
))

# ---------------------------------------------------------------------------
# 4. Now it is safe to import the modules under test.
# ---------------------------------------------------------------------------
import pytest  # noqa: E402

from services.image_builder import (  # noqa: E402
    _package_install_lines,
    _mkdir_lines,
    _generate_dockerfile,
)
from routes.environments import _bearer_token  # noqa: E402


# ===================================================================
# Test Group 1 — Package Install Line Generation
# ===================================================================
class TestPackageInstallLines:
    """Verify Dockerfile RUN lines for package installation."""

    def test_python_packages_with_versions(self):
        """Python packages produce 'pip install name==ver'."""
        pkgs = [{"name": "flask", "version": "3.0.0"}, {"name": "requests", "version": "2.31.0"}]
        lines = _package_install_lines("python", pkgs)
        assert len(lines) == 1
        assert "pip install --no-cache-dir" in lines[0]
        assert "flask==3.0.0" in lines[0]
        assert "requests==2.31.0" in lines[0]

    def test_python_packages_latest(self):
        """'latest' version omits '==ver'."""
        pkgs = [{"name": "numpy", "version": "latest"}]
        lines = _package_install_lines("python", pkgs)
        assert len(lines) == 1
        assert "numpy" in lines[0]
        assert "==" not in lines[0]

    def test_nodejs_packages(self):
        """Node.js packages produce 'npm install -g name@ver'."""
        pkgs = [{"name": "express", "version": "4.18.2"}]
        lines = _package_install_lines("nodejs", pkgs)
        assert len(lines) == 1
        assert "npm install -g" in lines[0]
        assert "express@4.18.2" in lines[0]

    def test_c_cpp_packages(self):
        """C/C++ packages produce 'apt-get install'."""
        pkgs = [{"name": "libssl-dev", "version": "latest"}, {"name": "cmake", "version": "latest"}]
        lines = _package_install_lines("c", pkgs)
        assert len(lines) == 1
        assert "apt-get" in lines[0]
        assert "libssl-dev" in lines[0]
        assert "cmake" in lines[0]

    def test_r_packages(self):
        """R packages produce Rscript -e 'install.packages(...)'."""
        pkgs = [{"name": "ggplot2", "version": "latest"}]
        lines = _package_install_lines("r", pkgs)
        assert len(lines) == 1
        assert "Rscript -e" in lines[0]
        assert "'ggplot2'" in lines[0]

    def test_java_packages_skipped(self):
        """Java packages return an empty list (logged warning)."""
        pkgs = [{"name": "spring-boot", "version": "3.0"}]
        lines = _package_install_lines("java", pkgs)
        assert lines == []

    def test_rust_packages_skipped(self):
        """Rust packages return an empty list (require Cargo.toml)."""
        pkgs = [{"name": "serde", "version": "1.0"}]
        lines = _package_install_lines("rust", pkgs)
        assert lines == []

    def test_empty_packages(self):
        """Empty list returns empty list."""
        assert _package_install_lines("python", []) == []

    def test_packages_with_no_name(self):
        """Entries without 'name' key are skipped."""
        pkgs = [{"version": "1.0"}, {"name": "", "version": "1.0"}]
        assert _package_install_lines("python", pkgs) == []


# ===================================================================
# Test Group 2 — Directory Creation Lines
# ===================================================================
class TestMkdirLines:
    """Verify Dockerfile RUN mkdir lines from file_structure metadata."""

    def test_mkdir_lines_with_folders(self):
        """Folders produce 'RUN mkdir -p /workspace/...'."""
        fs = [
            {"name": "src", "type": "folder"},
            {"name": "tests", "type": "folder"},
        ]
        lines = _mkdir_lines(fs)
        assert len(lines) == 1
        assert "mkdir -p" in lines[0]
        assert "/workspace/src" in lines[0]
        assert "/workspace/tests" in lines[0]

    def test_mkdir_lines_no_folders(self):
        """No folders returns empty list."""
        assert _mkdir_lines([]) == []

    def test_mkdir_lines_files_ignored(self):
        """File entries (not type 'folder') are skipped."""
        fs = [{"name": "main.py", "type": "file"}]
        assert _mkdir_lines(fs) == []


# ===================================================================
# Test Group 3 — Dockerfile Generation
# ===================================================================
class TestGenerateDockerfile:
    """Verify full Dockerfile generation for environments."""

    def test_basic_python_dockerfile(self):
        """Generates correct FROM, WORKDIR, CMD for Python."""
        df = _generate_dockerfile(
            language="python",
            language_version="3.12",
            packages=[],
            file_structure=[],
            scripts={},
            has_bridge=False,
            has_workspace_files=False,
        )
        assert "FROM python:3.12-slim" in df
        assert "WORKDIR /workspace" in df
        assert 'CMD ["bash"]' in df

    def test_unsupported_language_raises(self):
        """Invalid language/version raises ValueError."""
        with pytest.raises(ValueError, match="Unsupported language/version"):
            _generate_dockerfile(
                language="cobol",
                language_version="99",
                packages=[],
                file_structure=[],
                scripts={},
                has_bridge=False,
                has_workspace_files=False,
            )

    def test_dockerfile_with_workspace_files(self):
        """When workspace files exist, includes COPY workspace/ /workspace/."""
        df = _generate_dockerfile(
            language="python",
            language_version="3.11",
            packages=[],
            file_structure=[],
            scripts={},
            has_bridge=False,
            has_workspace_files=True,
        )
        assert "COPY workspace/ /workspace/" in df

    def test_dockerfile_with_bridge_scripts(self):
        """Includes COPY and chmod for the test bridge phase."""
        df = _generate_dockerfile(
            language="nodejs",
            language_version="22",
            packages=[],
            file_structure=[],
            scripts={"entrypoint": "test.sh"},
            has_bridge=True,
            has_workspace_files=False,
        )
        assert "COPY bridge/test/ /bridge/test/" in df
        assert "chmod +x" in df
        assert "/bridge/test/test.sh" in df

    def test_dockerfile_env_vars(self):
        """Sets BRIDGE_TEST_ENTRYPOINT env var."""
        df = _generate_dockerfile(
            language="python",
            language_version="3.10",
            packages=[],
            file_structure=[],
            scripts={"entrypoint": "start.sh"},
            has_bridge=True,
            has_workspace_files=False,
        )
        assert 'ENV BRIDGE_TEST_ENTRYPOINT="/bridge/test/start.sh"' in df

    def test_rust_dockerfile(self):
        """Rust stable maps to rust:1-slim-bookworm."""
        df = _generate_dockerfile(
            language="rust",
            language_version="stable",
            packages=[],
            file_structure=[],
            scripts={},
            has_bridge=False,
            has_workspace_files=False,
        )
        assert "FROM rust:1-slim-bookworm" in df

    def test_java_uses_non_alpine(self):
        """Java base must include useradd + bash; verify the -alpine suffix is gone."""
        df = _generate_dockerfile(
            language="java",
            language_version="21",
            packages=[],
            file_structure=[],
            scripts={},
            has_bridge=False,
            has_workspace_files=False,
        )
        assert "FROM eclipse-temurin:21-jdk" in df
        assert "alpine" not in df

    def test_python_313_supported(self):
        """Python 3.13 is in the base-image map."""
        df = _generate_dockerfile(
            language="python",
            language_version="3.13",
            packages=[],
            file_structure=[],
            scripts={},
            has_bridge=False,
            has_workspace_files=False,
        )
        assert "FROM python:3.13-slim" in df

    def test_cpp_11_supported(self):
        """C++11 is mapped (was missing from backend before this fix)."""
        df = _generate_dockerfile(
            language="cpp",
            language_version="C++11",
            packages=[],
            file_structure=[],
            scripts={},
            has_bridge=False,
            has_workspace_files=False,
        )
        assert "FROM gcc:14-bookworm" in df


# ===================================================================
# Test Group 4 — Bearer Token Extraction
# ===================================================================
class TestBearerToken:
    """Verify extraction of JWT bearer tokens from HTTP requests."""

    class _FakeRequest:
        """Minimal stand-in for aiohttp.web.Request."""
        def __init__(self, headers: dict):
            self.headers = headers

    def test_bearer_token_valid(self):
        """Extracts token from 'Bearer xxx' header."""
        req = self._FakeRequest({"Authorization": "Bearer my-jwt-token"})
        assert _bearer_token(req) == "my-jwt-token"

    def test_bearer_token_missing(self):
        """Returns None when no Authorization header."""
        req = self._FakeRequest({})
        assert _bearer_token(req) is None

    def test_bearer_token_wrong_scheme(self):
        """Returns None for 'Basic xxx'."""
        req = self._FakeRequest({"Authorization": "Basic dXNlcjpwYXNz"})
        assert _bearer_token(req) is None


# ===================================================================
# Test Group 5 — Environment Routes (pseudo-code)
# ===================================================================
# class TestEnvironmentRoutes:
#     """Pseudo-code tests for foundry/routes/environments.py route handlers.
#
#     These tests require a running aiohttp app with a database pool and
#     an image_builder instance. They describe intended behavior for
#     future integration testing.
#     """
#
#     async def test_post_environment_success(self, aiohttp_client):
#         """Multipart spec + workspace files -> 201 + env JSON.
#
#         Setup:
#             client = await aiohttp_client(app)
#             form = aiohttp.FormData()
#             form.add_field("spec", json.dumps({
#                 "name": "Python Intro",
#                 "language": "python",
#                 "language_version": "3.12",
#                 "packages": [{"name": "pytest", "version": "latest"}],
#                 "file_structure": [],
#                 "scripts": {},
#             }), content_type="application/json")
#             form.add_field("workspace_files", b"print('hello')",
#                            filename="main.py")
#
#         Act:
#             resp = await client.post("/api/environments", data=form,
#                                      headers={"Authorization": f"Bearer {valid_jwt}"})
#
#         Assert:
#             assert resp.status == 201
#             body = await resp.json()
#             assert body["name"] == "Python Intro"
#             assert body["language"] == "python"
#             assert "id" in body
#         """
#         pass
#
#     async def test_post_environment_missing_spec(self, aiohttp_client):
#         """Missing spec part -> 400.
#
#         Act:
#             form = aiohttp.FormData()
#             form.add_field("workspace_files", b"data", filename="f.txt")
#             resp = await client.post("/api/environments", data=form,
#                                      headers=auth_headers)
#
#         Assert:
#             assert resp.status == 400
#             assert "Missing 'spec' part" in await resp.text()
#         """
#         pass
#
#     async def test_post_environment_missing_name(self, aiohttp_client):
#         """Empty name -> 400.
#
#         Act:
#             form = aiohttp.FormData()
#             form.add_field("spec", json.dumps({
#                 "name": "",
#                 "language": "python",
#                 "language_version": "3.12",
#             }), content_type="application/json")
#             resp = await client.post("/api/environments", data=form,
#                                      headers=auth_headers)
#
#         Assert:
#             assert resp.status == 400
#             assert "'name' is required" in await resp.text()
#         """
#         pass
#
#     async def test_post_environment_unauthorized(self, aiohttp_client):
#         """No/invalid JWT -> 401.
#
#         Act:
#             resp = await client.post("/api/environments", data=form)
#
#         Assert:
#             assert resp.status == 401
#         """
#         pass
#
#     async def test_get_environments_returns_user_envs(self, aiohttp_client):
#         """Lists environments for authenticated user.
#
#         Setup:
#             # Create two environments for user A, one for user B
#
#         Act:
#             resp = await client.get("/api/environments",
#                                     headers=user_a_auth_headers)
#
#         Assert:
#             body = await resp.json()
#             assert len(body) == 2
#             assert all(e["owner_id"] == user_a_id for e in body)
#         """
#         pass
#
#     async def test_get_environment_by_id_not_found(self, aiohttp_client):
#         """Invalid env_id -> 404.
#
#         Act:
#             resp = await client.get("/api/environments/nonexistent-uuid",
#                                     headers=auth_headers)
#
#         Assert:
#             assert resp.status == 404
#         """
#         pass


# ===================================================================
# Test Group 6 — Project Routes (pseudo-code)
# ===================================================================
# class TestProjectRoutes:
#     """Pseudo-code tests for foundry/routes/projects.py route handlers.
#
#     These tests require a running aiohttp app with database, container_manager,
#     and a pre-built environment image.
#     """
#
#     async def test_get_or_create_project_existing(self, aiohttp_client):
#         """Returns existing project, starts container.
#
#         Setup:
#             # Pre-create project row in DB with status "stopped"
#             # Mock container_manager.start_project_container -> True
#
#         Act:
#             resp = await client.get(
#                 f"/api/projects/me/{course_id}/{assignment_id}",
#                 headers=auth_headers)
#
#         Assert:
#             assert resp.status == 200
#             body = await resp.json()
#             assert body["status"] == "running"
#             container_manager.start_project_container.assert_called_once()
#         """
#         pass
#
#     async def test_get_or_create_project_new(self, aiohttp_client):
#         """Creates container + DB row, returns 201.
#
#         Setup:
#             # Assign a "ready" environment to the assignment
#             # No existing project in DB
#             # Mock container_manager.create_project_container -> "container-id"
#             # Mock container_manager.start_project_container -> True
#
#         Act:
#             resp = await client.get(
#                 f"/api/projects/me/{course_id}/{assignment_id}",
#                 headers=auth_headers)
#
#         Assert:
#             assert resp.status == 201
#             body = await resp.json()
#             assert body["slug"].startswith("proj-")
#             assert body["status"] == "running"
#         """
#         pass
#
#     async def test_get_or_create_project_no_env(self, aiohttp_client):
#         """No assigned environment -> 404.
#
#         Setup:
#             # No environment linked to this assignment
#
#         Act:
#             resp = await client.get(
#                 f"/api/projects/me/{course_id}/{assignment_id}",
#                 headers=auth_headers)
#
#         Assert:
#             assert resp.status == 404
#             assert "No environment" in await resp.text()
#         """
#         pass
#
#     async def test_get_or_create_project_building(self, aiohttp_client):
#         """Environment still building -> 409.
#
#         Setup:
#             # Environment exists but build_status == "building"
#
#         Act:
#             resp = await client.get(
#                 f"/api/projects/me/{course_id}/{assignment_id}",
#                 headers=auth_headers)
#
#         Assert:
#             assert resp.status == 409
#             body = await resp.json()
#             assert body["build_status"] == "building"
#         """
#         pass
#
#     async def test_get_or_create_project_group(self, aiohttp_client):
#         """group_canvas_id resolves to shared project.
#
#         Setup:
#             # Create a project with group_canvas_id=42
#
#         Act:
#             resp = await client.get(
#                 f"/api/projects/me/{course_id}/{assignment_id}?group_canvas_id=42",
#                 headers=auth_headers)
#
#         Assert:
#             body = await resp.json()
#             assert body["group_canvas_id"] == 42
#         """
#         pass


# ===================================================================
# Test Group 7 — Assignment Routes (pseudo-code)
# ===================================================================
# class TestAssignmentRoutes:
#     """Pseudo-code tests for foundry/routes/assignments.py."""
#
#     async def test_put_assignment_env_success(self, aiohttp_client):
#         """Links environment to assignment.
#
#         Act:
#             resp = await client.put(
#                 f"/api/assignments/{course_id}/{assignment_id}/environment",
#                 json={"environment_id": env_uuid},
#                 headers=auth_headers)
#
#         Assert:
#             assert resp.status == 200
#             body = await resp.json()
#             assert body["environment_id"] == env_uuid
#         """
#         pass
#
#     async def test_put_assignment_env_missing_id(self, aiohttp_client):
#         """Missing environment_id -> 400.
#
#         Act:
#             resp = await client.put(
#                 f"/api/assignments/{course_id}/{assignment_id}/environment",
#                 json={},
#                 headers=auth_headers)
#
#         Assert:
#             assert resp.status == 400
#             assert "'environment_id' is required" in await resp.text()
#         """
#         pass
#
#     async def test_get_assignment_env_not_found(self, aiohttp_client):
#         """No mapping -> 404.
#
#         Act:
#             resp = await client.get(
#                 f"/api/assignments/999/999/environment",
#                 headers=auth_headers)
#
#         Assert:
#             assert resp.status == 404
#         """
#         pass


# ===================================================================
# Test Group 8 — Container Manager (pseudo-code)
# ===================================================================
# class TestContainerManager:
#     """Pseudo-code tests for foundry/services/container_manager.py.
#
#     These tests require a Docker daemon. They describe the expected
#     behavior of the ContainerManager class for future integration testing.
#     """
#
#     async def test_create_project_container(self, mock_docker):
#         """Creates network, volume, container with correct labels.
#
#         Setup:
#             cm = ContainerManager("unix:///var/run/docker.sock")
#             # Mock docker client
#
#         Act:
#             container_id = await cm.create_project_container(
#                 project_id="abcd1234-5678-...",
#                 template_image="bridgeide-env-test:latest",
#             )
#
#         Assert:
#             assert container_id is not None
#             mock_docker.networks.create.assert_called_once()
#             call_kwargs = mock_docker.containers.create.call_args.kwargs
#             assert call_kwargs["name"] == "project-abcd1234"
#             assert "bridgeide.project_id" in call_kwargs["labels"]
#             assert call_kwargs["security_opt"] == ["no-new-privileges:true"]
#             assert call_kwargs["cap_drop"] == ["ALL"]
#         """
#         pass
#
#     async def test_create_container_image_not_found(self, mock_docker):
#         """Missing image -> returns None, cleans up network.
#
#         Setup:
#             mock_docker.containers.create.side_effect = docker.errors.ImageNotFound("nope")
#
#         Act:
#             result = await cm.create_project_container("proj-id", "nonexistent:latest")
#
#         Assert:
#             assert result is None
#             # Network should have been cleaned up
#             mock_docker.networks.get.assert_called()
#         """
#         pass
#
#     async def test_start_project_container_already_running(self, mock_docker):
#         """No-op when container is already running.
#
#         Setup:
#             mock_container = Mock(status="running")
#             mock_docker.containers.get.return_value = mock_container
#
#         Act:
#             result = await cm.start_project_container("proj-id")
#
#         Assert:
#             assert result is True
#             mock_container.start.assert_not_called()
#         """
#         pass
#
#     async def test_stop_project_container(self, mock_docker):
#         """Stops running container.
#
#         Setup:
#             mock_container = Mock(status="running")
#             mock_docker.containers.get.return_value = mock_container
#
#         Act:
#             result = await cm.stop_project_container("proj-id")
#
#         Assert:
#             assert result is True
#             mock_container.stop.assert_called_once_with(timeout=10)
#         """
#         pass
#
#     async def test_delete_project_container(self, mock_docker):
#         """Removes container, network, and volume.
#
#         Act:
#             result = await cm.delete_project_container("proj-id")
#
#         Assert:
#             assert result is True
#             mock_container.stop.assert_called()
#             mock_container.remove.assert_called()
#             mock_docker.networks.get().remove.assert_called()
#             mock_docker.volumes.get().remove.assert_called()
#         """
#         pass
#
#     def test_naming_conventions(self):
#         """_network_name, _container_name, _volume_name use 'project-{id[:8]}-*'.
#
#         Setup:
#             cm = ContainerManager.__new__(ContainerManager)
#             project_id = "abcdef12-3456-7890-abcd-ef1234567890"
#
#         Assert:
#             assert cm._network_name(project_id) == "project-abcdef12-net"
#             assert cm._container_name(project_id) == "project-abcdef12"
#             assert cm._volume_name(project_id) == "project-abcdef12-workspace"
#         """
#         pass

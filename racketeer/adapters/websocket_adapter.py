"""WebSocket adapter for Socket.IO communication."""

import time

from racketeer.utils.auth_jwt import decode_token
from racketeer.services.collab_manager import CollabManager
from racketeer.utils.color import _deterministic_color
from racketeer.db.db import get_project_by_slug, get_user_is_teacher
from racketeer.models.project import Project
import socketio
from typing import Dict, Optional, Any, Set

from racketeer.services import container_lifecycle, redis_store, role_resolver
from racketeer.services.container_lifecycle import ContainerLifecycleError
from racketeer.services.container_service import ContainerService
from racketeer.services.file_service import FileService
from racketeer.services.terminal_service import TerminalService
from racketeer.models.project import ProjectRegistry
from racketeer.utils.logger import get_logger

logger = get_logger(__name__)


class WebSocketAdapter:
    """Adapter for handling WebSocket events via Socket.IO."""

    def __init__(
        self,
        sio: socketio.AsyncServer,
        container_service: ContainerService,
        file_service: FileService,
        terminal_service: TerminalService,
        project_registry: ProjectRegistry,
        collab_manager: CollabManager,
        app: Any = None,
    ):
        self.sio = sio
        self.container_service = container_service
        self.file_service = file_service
        self.terminal_service = terminal_service
        self.project_registry = project_registry
        self.collab_manager = collab_manager
        self.app = app

        # Track socket to project mapping
        self.socket_projects: Dict[str, str] = {}

        # Track sockets, cursors, and files
        self.socket_users: Dict[str, dict] = {}  # sid -> {user_id, display_name, color}
        self.socket_files: Dict[
            str, set
        ] = {}  # file_key -> set of sids watching that file
        self.sid_open_files: Dict[
            str, set
        ] = {}  # sid -> set of file_keys opened by this sid

        # Heartbeat tracking: project_name -> last heartbeat monotonic time
        self._last_heartbeat: Dict[str, float] = {}

        # Cache of read-only projects (populated via heartbeat responses)
        self._read_only_projects: Set[str] = set()

        # Buffer for test terminal output — replayed when CloudShell calls connectTerminal
        self._test_output_buffers: Dict[str, list] = {}

        # Register event handlers
        self._register_handlers()

    async def _maybe_heartbeat(self, project_name: str) -> None:
        """
        Refresh the Redis heartbeat TTL for the given project if enough time has
        elapsed since the last one. Updates the read-only cache from Redis.
        """
        now = time.monotonic()
        settings = self.app["settings"] if self.app and "settings" in self.app else None
        interval = settings.heartbeat_interval_seconds if settings else 60
        if now - self._last_heartbeat.get(project_name, 0) > interval:
            self._last_heartbeat[project_name] = now
            try:
                idle_timeout = settings.idle_timeout_seconds if settings else 600
                await redis_store.set_heartbeat(project_name, idle_timeout)
                read_only = await redis_store.is_readonly(project_name)
                if read_only:
                    self._read_only_projects.add(project_name)
                else:
                    self._read_only_projects.discard(project_name)
            except Exception as e:
                logger.warning(f"Heartbeat failed for '{project_name}': {e}")

    def _register_handlers(self):
        """Register all Socket.IO event handlers."""

        @self.sio.event
        async def connect(sid, environ, auth):
            """Handle client connection."""
            token = (auth or {}).get("token", "")
            payload = decode_token(token)
            if not payload:
                return False  # reject connection
            user_id = payload["sub"]
            display_name = payload.get("display_name") or payload.get(
                "email", "Unknown"
            )
            color = _deterministic_color(
                user_id
            )  # hash user_id → one of N preset hex colors

            # Extract project from query parameters
            query_string = environ.get("QUERY_STRING", "")
            params = dict(
                param.split("=") for param in query_string.split("&") if "=" in param
            )
            project_name = params.get("project", "")

            logger.info(f"Client connecting: {sid}, project: {project_name}")

            # Validate project exists — check static registry first, then DB.
            # Always fetch the DB row when available so we can read course_id for
            # role resolution below (even if the project is already in the registry).
            db_pool = self.app["db"] if self.app and "db" in self.app else None
            project_row: dict | None = None
            if db_pool is not None:
                project_row = await get_project_by_slug(db_pool, project_name)

            if not self.project_registry.project_exists(project_name):
                if project_row:
                    project = Project(
                        name=project_row["slug"],
                        container_name=project_row["container_name"],
                        image=project_row["docker_image"],
                    )
                    self.project_registry.register_project(project_name, project)
                    logger.info(
                        f"Registered dynamic project from DB: {project_name}"
                    )
                else:
                    logger.warning(f"Invalid project: {project_name}")
                    await self.sio.emit(
                        "folderError",
                        f"Project '{project_name}' not found",
                        room=sid,
                    )
                    await self.sio.disconnect(sid)
                    return False

            # Determine instructor status. For projects tied to a Canvas course,
            # ask Doorman (which checks Canvas enrollments) so the role is per-course
            # and reflects current Canvas state. For projects without a course_id
            # (dev/playground), fall back to the users.is_teacher flag.
            settings_obj = (
                self.app["settings"] if self.app and "settings" in self.app else None
            )
            course_id = project_row.get("course_id") if project_row else None
            if course_id is not None and settings_obj is not None:
                is_teacher = await role_resolver.is_teacher_for_course(
                    token, int(course_id), settings_obj.doorman_url
                )
            elif db_pool is not None:
                is_teacher = await get_user_is_teacher(db_pool, user_id)
            else:
                is_teacher = False

            self.socket_users[sid] = {
                "user_id": user_id,
                "display_name": display_name,
                "color": color,
                "is_teacher": is_teacher,
            }

            # Store project association
            self.socket_projects[sid] = project_name

            # Start container on-demand
            settings = self.app["settings"] if self.app and "settings" in self.app else None
            try:
                await container_lifecycle.start_container(project_name, settings)
            except ContainerLifecycleError as e:
                logger.error(f"Failed to start container for project '{project_name}': {e}")
                await self.sio.emit(
                    "folderError", "Failed to start project container", room=sid
                )
                await self.sio.disconnect(sid)
                return False
            except Exception as e:
                logger.error(f"Unexpected error starting container for project '{project_name}': {e}")
                await self.sio.emit(
                    "folderError", "Failed to start project container", room=sid
                )
                await self.sio.disconnect(sid)
                return False

            logger.info(f"Client connected: {sid} -> {project_name}")
            return True

        @self.sio.event
        async def disconnect(sid):
            """Handle client disconnection."""
            project_name = self.socket_projects.get(sid)
            logger.info(f"Client disconnected: {sid}, project: {project_name}")

            # Remove socket from socket_files entries and notify peers
            user = self.socket_users.get(sid, {})
            for file_set in self.socket_files.values():
                if sid in file_set:
                    for peer_sid in file_set - {sid}:
                        await self.sio.emit(
                            "removeCursor",
                            {
                                "user_id": user["user_id"],
                            },
                            room=peer_sid,
                        )
                    file_set.discard(sid)

            # Clean up socket mapping
            if sid in self.socket_projects:
                del self.socket_projects[sid]
            if sid in self.socket_users:
                del self.socket_users[sid]
            if sid in self.sid_open_files:
                del self.sid_open_files[sid]

            # Note: We don't stop containers or close terminals on disconnect
            # to support reconnection and multi-user scenarios

        @self.sio.event
        async def openFile(sid, file_path):
            """
            load file, register in collab_manager, add to socket_files

            return {version, doc, cursors}
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"accepted": False, "error": "Not connected to a project"}
            # Read current on-disk content
            result = await self.file_service.read_file(project_name, file_path)
            if not result["success"]:
                return {"error": result["error"]}

            # get_or_create: seeds from disk if first open, otherwise returns live state
            doc_state = self.collab_manager.get_or_create_doc(
                project_name, file_path, result["data"]
            )

            # Update socket file dict
            file_key = f"{project_name}:{file_path}"
            if file_key not in self.socket_files:
                self.socket_files[file_key] = set()
            self.socket_files[file_key].add(sid)

            # Track which files this sid has open (for disconnect cleanup)
            if sid not in self.sid_open_files:
                self.sid_open_files[sid] = set()
            self.sid_open_files[sid].add(file_key)

            return {
                "version": doc_state["version"],
                "doc": doc_state["doc"],
                "cursors": self.collab_manager.get_cursors(project_name, file_path),
            }

        @self.sio.event
        async def pushUpdates(sid, file_path, client_version, updates):
            """
            Apply via collab_manager, persist to disk, broadcast pullUpdates to peers
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"accepted": False, "error": "Not connected to a project"}

            await self._maybe_heartbeat(project_name)

            if project_name in self._read_only_projects:
                await self.sio.emit(
                    "fileError",
                    "This project is read-only: the assignment due date has passed.",
                    room=sid,
                )
                return {"accepted": False, "error": "Project is read-only"}

            file_key = f"{project_name}:{file_path}"
            result = self.collab_manager.push_updates(
                project_name, file_path, client_version, updates
            )

            if result["accepted"]:
                # Persist to disk
                doc = self.collab_manager.get_doc(project_name, file_path)
                await self.file_service.write_file(project_name, file_path, doc)

                # Broadcast to all other sids watching this file
                peers = self.socket_files.get(file_key, set()) - {sid}
                for peer_sid in peers:
                    await self.sio.emit(
                        "pullUpdates",
                        {
                            "file_path": file_path,
                            "version": result["version"],
                            "updates": updates,
                        },
                        room=peer_sid,
                    )

            return result

        @self.sio.event
        async def cursorUpdate(sid, file_path, anchor, head):
            """
            store cursor, broadcast to peers in socket_files[file_key]
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return

            user = self.socket_users.get(sid, {})
            file_key = f"{project_name}:{file_path}"

            self.collab_manager.update_cursor(
                project_name,
                file_path,
                user["user_id"],
                {"anchor": anchor, "head": head},
            )

            peers = self.socket_files.get(file_key, set()) - {sid}
            for peer_sid in peers:
                await self.sio.emit(
                    "cursorUpdate",
                    {
                        "file_path": file_path,
                        "user_id": user["user_id"],
                        "display_name": user["display_name"],
                        "color": user["color"],
                        "anchor": anchor,
                        "head": head,
                    },
                    room=peer_sid,
                )

        @self.sio.event
        async def getFileContents(sid, client_file_path):
            """
            Read file contents.

            Args:
                sid: Socket ID
                client_file_path: File path relative to project root
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"success": False, "error": "Not connected to a project"}

            await self._maybe_heartbeat(project_name)

            exec_user = "root" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"
            result = await self.file_service.read_file(project_name, client_file_path, exec_user)
            return result

        @self.sio.event
        async def updateFile(sid, client_file_path, new_content):
            """
            Write file contents.

            Args:
                sid: Socket ID
                client_file_path: File path relative to project root
                new_content: New file content
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                await self.sio.emit("fileError", "Not connected to a project", room=sid)
                return

            await self._maybe_heartbeat(project_name)

            if project_name in self._read_only_projects:
                await self.sio.emit(
                    "fileError",
                    "This project is read-only: the assignment due date has passed.",
                    room=sid,
                )
                return

            exec_user = "root" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"
            result = await self.file_service.write_file(
                project_name, client_file_path, new_content, exec_user
            )
            if not result["success"]:
                error_msg = result.get("error", "Unknown error")
                await self.sio.emit("fileError", error_msg, room=sid)

        @self.sio.event
        async def getProjectStructure(sid):
            """
            Get project directory structure.

            Args:
                sid: Socket ID
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"success": False, "error": "Not connected to a project"}

            exec_user = "root" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"
            result = await self.file_service.get_project_structure(project_name, exec_user)
            return result

        @self.sio.event
        async def addItem(sid, action):
            """
            Create new file or directory.

            Args:
                sid: Socket ID
                action: Dictionary with itemPath and isDirectory
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"success": False, "error": "Not connected to a project"}

            await self._maybe_heartbeat(project_name)

            if project_name in self._read_only_projects:
                await self.sio.emit(
                    "fileError",
                    "This project is read-only: the assignment due date has passed.",
                    room=sid,
                )
                return {"success": False, "error": "Project is read-only"}

            item_path = action.get("itemPath", "")
            is_directory = action.get("isDirectory", False)
            exec_user = "root" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"

            result = await self.file_service.create_item(
                project_name, item_path, is_directory, exec_user
            )
            return result

        @self.sio.event
        async def moveItem(sid, action):
            """
            Move/rename file or directory.

            Args:
                sid: Socket ID
                action: Dictionary with itemPath and newItemPath
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"success": False, "error": "Not connected to a project"}

            await self._maybe_heartbeat(project_name)

            if project_name in self._read_only_projects:
                await self.sio.emit(
                    "fileError",
                    "This project is read-only: the assignment due date has passed.",
                    room=sid,
                )
                return {"success": False, "error": "Project is read-only"}

            source_path = action.get("itemPath", "")
            dest_path = action.get("newItemPath", "")
            exec_user = "root" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"

            result = await self.file_service.move_item(
                project_name, source_path, dest_path, exec_user
            )
            return result

        @self.sio.event
        async def renameItem(sid, action):
            """
            Rename file or directory (same as move).

            Args:
                sid: Socket ID
                action: Dictionary with itemPath and newItemPath
            """
            # Rename is the same as move
            return await moveItem(sid, action)

        @self.sio.event
        async def deleteItem(sid, action):
            """
            Delete file or directory.

            Args:
                sid: Socket ID
                action: Dictionary with itemPath
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"success": False, "error": "Not connected to a project"}

            await self._maybe_heartbeat(project_name)

            if project_name in self._read_only_projects:
                await self.sio.emit(
                    "fileError",
                    "This project is read-only: the assignment due date has passed.",
                    room=sid,
                )
                return {"success": False, "error": "Project is read-only"}

            item_path = action.get("itemPath", "")
            exec_user = "root" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"

            result = await self.file_service.delete_item(project_name, item_path, exec_user)
            return result

        @self.sio.event
        async def duplicateItem(sid, action):
            """
            Duplicate file or directory.

            Args:
                sid: Socket ID
                action: Dictionary with itemPath
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"success": False, "error": "Not connected to a project"}

            await self._maybe_heartbeat(project_name)

            if project_name in self._read_only_projects:
                await self.sio.emit(
                    "fileError",
                    "This project is read-only: the assignment due date has passed.",
                    room=sid,
                )
                return {"success": False, "error": "Project is read-only"}

            item_path = action.get("itemPath", "")
            exec_user = "root" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"

            # Generate unique name for duplicate
            new_path = await self.file_service.get_duplicate_name(
                project_name, item_path
            )
            if not new_path:
                return []

            result = await self.file_service.duplicate_item(
                project_name, item_path, new_path, exec_user
            )
            return result

        @self.sio.event
        async def connectTerminal(sid, data):
            """
            Create new terminal session.

            Args:
                sid: Socket ID
                data: Dictionary with terminal id, rows, and cols
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"success": False, "error": "Not connected to a project"}

            await self._maybe_heartbeat(project_name)

            terminal_id = data.get("id", "")
            rows = data.get("rows", None)
            cols = data.get("cols", None)

            # Register output callback for this terminal
            async def output_callback(term_id, data):
                if data is None:
                    # Terminal exited
                    await self.sio.emit("terminalExited", term_id, room=sid)
                else:
                    # Terminal output
                    await self.sio.emit(
                        "terminalOutput", {"id": term_id, "data": data}, room=sid
                    )

            self.terminal_service.register_output_callback(terminal_id, output_callback)

            # Case A: terminal still running (slow test) — replay buffered output then stream live
            existing = self.terminal_service.get_terminal(project_name, terminal_id)
            if existing:
                for chunk in self._test_output_buffers.pop(terminal_id, []):
                    await self.sio.emit("terminalOutput", {"id": terminal_id, "data": chunk}, room=sid)
                logger.info(f"Reconnecting to existing terminal {terminal_id}")
                return {"success": True, "terminalId": terminal_id}

            # Case B: terminal already finished but buffer saved — replay full run
            if terminal_id in self._test_output_buffers:
                for chunk in self._test_output_buffers.pop(terminal_id):
                    await self.sio.emit("terminalOutput", {"id": terminal_id, "data": chunk}, room=sid)
                return {"success": True, "terminalId": terminal_id}

            exec_user = "root" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"

            # Create terminal
            created_id = await self.terminal_service.create_terminal(
                project_name,
                terminal_id=terminal_id,
                rows=rows,
                cols=cols,
                user=exec_user,
            )

            if created_id:
                logger.info(
                    f"Terminal connected: {terminal_id} for project {project_name}"
                )
                return {"success": True, "terminalId": created_id}
            else:
                logger.error(
                    f"Failed to create terminal {terminal_id} for project {project_name}"
                )
                return {"success": False, "error": "Failed to create terminal"}

        @self.sio.event
        async def terminalInput(sid, data):
            """
            Send input to terminal.

            Args:
                sid: Socket ID
                data: Dictionary with terminal id and input data
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"success": False}

            await self._maybe_heartbeat(project_name)

            terminal_id = data.get("id", "")
            input_data = data.get("data", "")

            success = await self.terminal_service.write_input(terminal_id, input_data)
            return {"success": success}

        @self.sio.event
        async def terminalResize(sid, data):
            """
            Resize terminal.

            Args:
                sid: Socket ID
                data: Dictionary with terminal id, rows, and cols
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return

            terminal_id = data.get("id", "")
            rows = data.get("rows", 30)
            cols = data.get("cols", 80)

            await self.terminal_service.resize_terminal(terminal_id, rows, cols)

        @self.sio.event
        async def disconnectTerminal(sid, data):
            """
            Close terminal session.

            Args:
                sid: Socket ID
                data: Dictionary with terminal id
            """
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return

            terminal_id = data.get("id", "") if isinstance(data, dict) else data

            # Unregister callback
            self.terminal_service.unregister_output_callback(terminal_id)

            # Close terminal
            await self.terminal_service.close_terminal(terminal_id)
            logger.info(f"Terminal disconnected: {terminal_id}")

        @self.sio.event
        async def runScript(sid, data):
            """
            Run the test script as root in a new terminal (instructor only).

            Args:
                sid: Socket ID
                data: Empty dict (no payload needed)
            """
            user = self.socket_users.get(sid, {})
            if not user.get("is_teacher"):
                return {"success": False, "error": "Not authorized"}

            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"success": False, "error": "Not connected to a project"}

            await self._maybe_heartbeat(project_name)

            terminal_id = f"__bridge_test_{int(time.time())}"
            self._test_output_buffers[terminal_id] = []

            async def output_callback(term_id, output_data):
                if output_data is None:
                    await self.sio.emit("terminalExited", term_id, room=sid)
                else:
                    if term_id in self._test_output_buffers:
                        self._test_output_buffers[term_id].append(output_data)
                    await self.sio.emit(
                        "terminalOutput", {"id": term_id, "data": output_data}, room=sid
                    )

            self.terminal_service.register_output_callback(terminal_id, output_callback)

            result = await self.terminal_service.create_terminal(
                project_name,
                terminal_id=terminal_id,
                rows=24,
                cols=80,
                user="root",
                command=["sh", "-c", 'exec "$BRIDGE_TEST_ENTRYPOINT"'],
            )

            if result:
                return {"success": True, "terminalId": terminal_id}
            return {"success": False, "error": "Failed to start test script"}

    def get_project_for_socket(self, sid: str) -> Optional[str]:
        """
        Get project name for socket.

        Args:
            sid: Socket ID

        Returns:
            Project name or None
        """
        return self.socket_projects.get(sid)

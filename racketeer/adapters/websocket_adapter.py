"""WebSocket adapter for Socket.IO communication."""

import asyncio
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

        # Live file tree sync — snapshot diff + debounce timers
        self._last_known_structure: Dict[str, list] = {}
        self._tree_refresh_timers: Dict[str, asyncio.TimerHandle] = {}

        # Locked file paths per project (populated from Foundry on connect)
        self._locked_paths: Dict[str, Set[str]] = {}

        # Active cross-node proxy sessions: sid -> aiohttp.ClientSession
        self._proxied_sids: Dict[str, Any] = {}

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

    async def _emit_file_tree_update(self, project_name: str) -> None:
        result = await self.file_service.get_project_structure(project_name, "runner")
        if not result["success"]:
            return
        new_structure = result["data"]
        if new_structure != self._last_known_structure.get(project_name):
            self._last_known_structure[project_name] = new_structure
            await self.sio.emit("fileTreeUpdate", new_structure, room=project_name)

    def _schedule_tree_refresh(self, project_name: str) -> None:
        loop = asyncio.get_event_loop()
        existing = self._tree_refresh_timers.get(project_name)
        if existing:
            existing.cancel()
        handle = loop.call_later(
            1.0,
            lambda: asyncio.ensure_future(self._emit_file_tree_update(project_name)),
        )
        self._tree_refresh_timers[project_name] = handle

    async def _claim_or_proxy(self, sid: str, project_name: str) -> bool:
        """
        Claim ownership of a project container for this node.

        Returns True if this node owns it (proceed normally), False if we should
        proxy to another node (connection handled elsewhere).
        """
        import aiohttp

        settings = self.app["settings"] if self.app and "settings" in self.app else None
        if not settings:
            return True

        node_id = settings.node_id
        claimed = await redis_store.claim_project(project_name, node_id)
        if claimed:
            return True

        owner_node = await redis_store.get_project_owner(project_name)
        if owner_node == node_id:
            return True

        if owner_node:
            owner_addr = await redis_store.get_node_addr(owner_node)
            if owner_addr:
                asyncio.ensure_future(self._proxy_connection(sid, project_name, owner_addr))
                return False

        # Owner node gone — reclaim
        await redis_store.release_project(project_name)
        await redis_store.claim_project(project_name, node_id)
        return True

    async def _proxy_connection(self, sid: str, project_name: str, target_addr: str) -> None:
        """Proxy a Socket.IO connection transparently to another node."""
        import aiohttp

        target_url = f"ws://{target_addr}/racketeer/socket.io/?project={project_name}&EIO=4&transport=websocket"
        try:
            session = aiohttp.ClientSession()
            self._proxied_sids[sid] = session

            async with session.ws_connect(target_url) as ws:
                async def forward_from_client():
                    async for msg in ws:
                        if msg.type in (aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY):
                            await self.sio.emit("proxy_data", msg.data, room=sid)
                        elif msg.type == aiohttp.WSMsgType.CLOSED:
                            break

                asyncio.ensure_future(forward_from_client())
                logger.info(f"Proxying {sid} → {target_addr} for project {project_name}")
        except Exception as e:
            logger.error(f"Proxy connection failed for {sid} → {target_addr}: {e}")
            await self.sio.disconnect(sid)
        finally:
            self._proxied_sids.pop(sid, None)

    async def _load_locked_paths(self, project_name: str) -> None:
        """Fetch locked file paths from Foundry and cache them."""
        settings = self.app["settings"] if self.app and "settings" in self.app else None
        if not settings:
            return
        import aiohttp

        foundry_url = getattr(settings, "foundry_url", None)
        if not foundry_url:
            return
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{foundry_url}/projects/{project_name}/environment",
                    timeout=aiohttp.ClientTimeout(total=5),
                ) as resp:
                    if resp.status != 200:
                        return
                    data = await resp.json()
        except Exception as e:
            logger.warning(f"Could not fetch locked paths for '{project_name}': {e}")
            return

        locked: Set[str] = set()
        def _collect_locked(nodes):
            for node in (nodes or []):
                if node.get("locked"):
                    locked.add(node["path"])
                _collect_locked(node.get("children", []))

        _collect_locked(data.get("file_structure", []))
        self._locked_paths[project_name] = locked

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

            # Claim project ownership or proxy to owning node
            if not await self._claim_or_proxy(sid, project_name):
                return False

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

            # Join the project room so fileTreeUpdate broadcasts reach this client
            await self.sio.enter_room(sid, project_name)

            # Load locked paths in background (non-blocking)
            asyncio.ensure_future(self._load_locked_paths(project_name))

            logger.info(f"Client connected: {sid} -> {project_name}")
            return True

        @self.sio.event
        async def disconnect(sid):
            """Handle client disconnection."""
            project_name = self.socket_projects.get(sid)
            logger.info(f"Client disconnected: {sid}, project: {project_name}")

            # Remove socket from socket_files entries, broadcast awareness-remove to peers
            user = self.socket_users.get(sid, {})
            client_id = user.get("user_id", sid)
            open_files = self.sid_open_files.get(sid, set())

            for file_key in list(open_files):
                file_set = self.socket_files.get(file_key, set())
                file_set.discard(sid)
                # Broadcast Yjs awareness removal to remaining peers
                _, _, file_path = file_key.partition(":")
                for peer_sid in file_set:
                    await self.sio.emit(
                        "yjs-awareness-remove",
                        {"file_path": file_path, "client_id": client_id},
                        room=peer_sid,
                    )

            # Clean up socket mapping
            if sid in self.socket_projects:
                del self.socket_projects[sid]
            if sid in self.socket_users:
                del self.socket_users[sid]
            if sid in self.sid_open_files:
                del self.sid_open_files[sid]

            # Release project ownership if no more clients for this project
            if project_name:
                remaining = [
                    p for p in self.socket_projects.values() if p == project_name
                ]
                if not remaining:
                    await redis_store.release_project(project_name)
                    # Cancel any pending tree refresh timer
                    handle = self._tree_refresh_timers.pop(project_name, None)
                    if handle:
                        handle.cancel()

            # Note: We don't stop containers or close terminals on disconnect
            # to support reconnection and multi-user scenarios

        @self.sio.event
        async def openFile(sid, file_path):
            """Open a file: seed Y.Doc from disk if first open, emit yjs-init to client."""
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return {"success": False, "error": "Not connected to a project"}

            exec_user = "instructor" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"
            result = await self.file_service.read_file(project_name, file_path, exec_user)
            if not result["success"]:
                return {"success": False, "error": result["error"]}

            initial_doc_bytes = self.collab_manager.open_file(
                project_name, file_path, result["data"]
            )

            file_key = f"{project_name}:{file_path}"
            if file_key not in self.socket_files:
                self.socket_files[file_key] = set()
            self.socket_files[file_key].add(sid)

            if sid not in self.sid_open_files:
                self.sid_open_files[sid] = set()
            self.sid_open_files[sid].add(file_key)

            await self.sio.emit(
                "yjs-init",
                {
                    "file_path": file_path,
                    "doc": list(initial_doc_bytes),
                    "awareness": self.collab_manager.get_awareness(project_name, file_path),
                },
                room=sid,
            )
            return {"success": True}

        @self.sio.event
        async def yjs_update(sid, file_path, update):
            """Apply a Yjs binary update, persist to disk, broadcast to peers."""
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return

            await self._maybe_heartbeat(project_name)

            if project_name in self._read_only_projects:
                return

            is_teacher = self.socket_users.get(sid, {}).get("is_teacher", False)
            if file_path in self._locked_paths.get(project_name, set()) and not is_teacher:
                return

            update_bytes = bytes(update)
            new_content = self.collab_manager.apply_update(project_name, file_path, update_bytes)

            exec_user = "instructor" if is_teacher else "runner"
            await self.file_service.write_file(project_name, file_path, new_content, exec_user)

            file_key = f"{project_name}:{file_path}"
            peers = self.socket_files.get(file_key, set()) - {sid}
            for peer_sid in peers:
                await self.sio.emit(
                    "yjs-update",
                    {"file_path": file_path, "update": list(update_bytes)},
                    room=peer_sid,
                )

        @self.sio.event
        async def yjs_awareness(sid, file_path, state):
            """Store awareness state and broadcast to peers."""
            project_name = self.socket_projects.get(sid)
            if not project_name:
                return

            user = self.socket_users.get(sid, {})
            client_id = user.get("user_id", sid)
            self.collab_manager.update_awareness(project_name, file_path, client_id, state)

            file_key = f"{project_name}:{file_path}"
            peers = self.socket_files.get(file_key, set()) - {sid}
            for peer_sid in peers:
                await self.sio.emit(
                    "yjs-awareness",
                    {"file_path": file_path, "client_id": client_id, "state": state},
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

            exec_user = "instructor" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"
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

            exec_user = "instructor" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"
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

            exec_user = "instructor" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"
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
            exec_user = "instructor" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"

            result = await self.file_service.create_item(
                project_name, item_path, is_directory, exec_user
            )
            if result.get("success"):
                await self._emit_file_tree_update(project_name)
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
            exec_user = "instructor" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"

            result = await self.file_service.move_item(
                project_name, source_path, dest_path, exec_user
            )
            if result.get("success"):
                await self._emit_file_tree_update(project_name)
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
            exec_user = "instructor" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"

            result = await self.file_service.delete_item(project_name, item_path, exec_user)
            if result.get("success"):
                await self._emit_file_tree_update(project_name)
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
            exec_user = "instructor" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"

            # Generate unique name for duplicate
            new_path = await self.file_service.get_duplicate_name(
                project_name, item_path
            )
            if not new_path:
                return []

            result = await self.file_service.duplicate_item(
                project_name, item_path, new_path, exec_user
            )
            if result.get("success"):
                await self._emit_file_tree_update(project_name)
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
            _proj = project_name

            async def output_callback(term_id, data):
                if data is None:
                    # Terminal exited
                    await self.sio.emit("terminalExited", term_id, room=sid)
                else:
                    # Terminal output
                    await self.sio.emit(
                        "terminalOutput", {"id": term_id, "data": data}, room=sid
                    )
                    self._schedule_tree_refresh(_proj)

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

            exec_user = "instructor" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"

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
                user="instructor",
                command=["sh", "-c", 'exec "$BRIDGE_TEST_ENTRYPOINT"'],
            )

            if result:
                return {"success": True, "terminalId": terminal_id}
            return {"success": False, "error": "Failed to start test script"}

        @self.sio.event
        async def searchFiles(sid, query):
            """Search file contents in the project container."""
            project_name = self.socket_projects.get(sid)
            if not project_name or not query:
                return []
            result = await self.file_service.search_in_files(project_name, str(query))
            return result.get("data", []) if result.get("success") else []

    def get_project_for_socket(self, sid: str) -> Optional[str]:
        """
        Get project name for socket.

        Args:
            sid: Socket ID

        Returns:
            Project name or None
        """
        return self.socket_projects.get(sid)

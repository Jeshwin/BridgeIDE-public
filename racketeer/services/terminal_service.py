"""Terminal/PTY session management service."""

import asyncio
import uuid
from typing import Dict, Optional, Callable, Any
from dataclasses import dataclass

from racketeer.services.container_service import ContainerService
from racketeer.models.project import ProjectRegistry
from racketeer.config.settings import Settings
from racketeer.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class TerminalSession:
    """Terminal session data."""
    terminal_id: str
    project_name: str
    exec_id: str
    socket: Any
    output_task: Optional[asyncio.Task] = None
    rows: int = 30
    cols: int = 80
    closed: bool = False
    user: str = "runner"
    command: Optional[list] = None


class TerminalService:
    """Service for managing terminal sessions."""

    def __init__(
        self,
        container_service: ContainerService,
        project_registry: ProjectRegistry,
        settings: Settings,
    ):
        """
        Initialize terminal service.

        Args:
            container_service: Container service instance
            project_registry: Project registry instance
            settings: Application settings
        """
        self.container_service = container_service
        self.project_registry = project_registry
        self.settings = settings

        # Store terminals: {project_name: {terminal_id: TerminalSession}}
        self.terminals: Dict[str, Dict[str, TerminalSession]] = {}

        # Output callbacks: {terminal_id: callback}
        self.output_callbacks: Dict[str, Callable] = {}

    def _generate_terminal_id(self) -> str:
        """Generate unique terminal ID."""
        return str(uuid.uuid4())

    async def create_terminal(
        self,
        project_name: str,
        terminal_id: Optional[str] = None,
        rows: Optional[int] = None,
        cols: Optional[int] = None,
        user: str = "runner",
        command: Optional[list] = None,
    ) -> Optional[str]:
        """
        Create new terminal session.

        Args:
            project_name: Project name
            terminal_id: Terminal ID (generated if not provided)
            rows: Terminal height (uses default if not provided)
            cols: Terminal width (uses default if not provided)

        Returns:
            Terminal ID or None on error
        """
        project = self.project_registry.get_project(project_name)
        if not project:
            logger.error(f"Project not found: {project_name}")
            return None

        # Generate or use provided terminal ID
        term_id = terminal_id or self._generate_terminal_id()

        # Default dimensions
        term_rows = rows or self.settings.default_terminal_rows
        term_cols = cols or self.settings.default_terminal_cols

        # Create interactive exec session
        exec_result = await self.container_service.exec_interactive(
            project_name,
            command or self.settings.default_shell,
            environment={
                'TERM': 'xterm-256color',
                'COLORTERM': 'truecolor',
            },
            user=user,
        )

        if not exec_result:
            logger.error(f"Failed to create terminal for project: {project_name}")
            return None

        # Create terminal session
        session = TerminalSession(
            terminal_id=term_id,
            project_name=project_name,
            exec_id=exec_result['exec_id'],
            socket=exec_result['socket'],
            rows=term_rows,
            cols=term_cols,
            user=user,
            command=command,
        )

        # Store session
        if project_name not in self.terminals:
            self.terminals[project_name] = {}
        self.terminals[project_name][term_id] = session

        # Resize terminal
        await self.container_service.resize_exec(
            exec_result['exec_id'],
            term_rows,
            term_cols,
        )

        # Start output reading task
        session.output_task = asyncio.create_task(
            self._read_output(session)
        )

        logger.info(f"Created terminal {term_id} for project {project_name}")
        return term_id

    async def _read_output(self, session: TerminalSession):
        """
        Read output from terminal and send to callback.

        Args:
            session: Terminal session
        """
        try:
            while not session.closed:
                # Read from socket (blocking, so run in executor)
                loop = asyncio.get_event_loop()
                data = await loop.run_in_executor(
                    None,
                    session.socket._sock.recv,
                    4096
                )

                if not data:
                    # Terminal exited
                    logger.info(f"Terminal {session.terminal_id} exited")
                    await self._handle_terminal_exit(session)
                    break

                # Decode and send to callback
                try:
                    output = data.decode('utf-8')
                    if session.terminal_id in self.output_callbacks:
                        callback = self.output_callbacks[session.terminal_id]
                        # Call callback (might be async)
                        if asyncio.iscoroutinefunction(callback):
                            await callback(session.terminal_id, output)
                        else:
                            callback(session.terminal_id, output)
                except UnicodeDecodeError:
                    # Binary data, send as-is or ignore
                    logger.warning(f"Binary data from terminal {session.terminal_id}")

        except Exception as e:
            logger.error(f"Error reading terminal output {session.terminal_id}: {e}")
            await self._handle_terminal_exit(session)

    async def _handle_terminal_exit(self, session: TerminalSession):
        """
        Handle terminal exit (auto-respawn).

        Args:
            session: Terminal session
        """
        if session.closed:
            return

        # Notify callback about exit
        if session.terminal_id in self.output_callbacks:
            callback = self.output_callbacks[session.terminal_id]
            # Send exit notification
            if asyncio.iscoroutinefunction(callback):
                await callback(session.terminal_id, None)  # None indicates exit
            else:
                callback(session.terminal_id, None)

        # Only auto-respawn interactive shells (no command); one-shot command terminals exit cleanly
        if session.command is not None:
            self._close_session(session)
            return

        logger.info(f"Auto-respawning terminal {session.terminal_id}")

        # Preserve the callback before closing (create_terminal won't re-register it)
        saved_callback = self.output_callbacks.get(session.terminal_id)

        # Close current session
        self._close_session(session)

        # Re-register the callback so the new session can deliver output
        if saved_callback:
            self.output_callbacks[session.terminal_id] = saved_callback

        # Create new terminal with same ID, user, and command
        new_term_id = await self.create_terminal(
            session.project_name,
            terminal_id=session.terminal_id,
            rows=session.rows,
            cols=session.cols,
            user=session.user,
            command=session.command,
        )

        if not new_term_id:
            logger.error(f"Failed to respawn terminal {session.terminal_id}")

    def _close_session(self, session: TerminalSession):
        """
        Close terminal session.

        Args:
            session: Terminal session
        """
        session.closed = True

        # Close socket
        try:
            session.socket.close()
        except Exception as e:
            logger.debug(f"Error closing socket for terminal {session.terminal_id}: {e}")

        # Cancel output task
        if session.output_task and not session.output_task.done():
            session.output_task.cancel()

    async def write_input(self, terminal_id: str, data: str) -> bool:
        """
        Write input to terminal.

        Args:
            terminal_id: Terminal ID
            data: Input data to write

        Returns:
            True if successful, False otherwise
        """
        session = self._get_session(terminal_id)
        if not session:
            logger.warning(f"Terminal not found: {terminal_id}")
            return False

        if session.closed:
            logger.warning(f"Terminal is closed: {terminal_id}")
            return False

        try:
            # Write to socket
            session.socket._sock.send(data.encode('utf-8'))
            return True
        except Exception as e:
            logger.error(f"Error writing to terminal {terminal_id}: {e}")
            return False

    async def resize_terminal(self, terminal_id: str, rows: int, cols: int) -> bool:
        """
        Resize terminal.

        Args:
            terminal_id: Terminal ID
            rows: New height
            cols: New width

        Returns:
            True if successful, False otherwise
        """
        session = self._get_session(terminal_id)
        if not session:
            logger.warning(f"Terminal not found: {terminal_id}")
            return False

        # Update session dimensions
        session.rows = rows
        session.cols = cols

        # Resize exec
        success = await self.container_service.resize_exec(session.exec_id, rows, cols)

        if success:
            logger.debug(f"Resized terminal {terminal_id} to {rows}x{cols}")
        else:
            logger.error(f"Failed to resize terminal {terminal_id}")

        return success

    async def close_terminal(self, terminal_id: str) -> bool:
        """
        Close terminal (without respawn).

        Args:
            terminal_id: Terminal ID

        Returns:
            True if successful, False otherwise
        """
        session = self._get_session(terminal_id)
        if not session:
            logger.warning(f"Terminal not found: {terminal_id}")
            return False

        logger.info(f"Closing terminal {terminal_id}")

        # Remove from registry before closing to prevent respawn
        project_name = session.project_name
        if project_name in self.terminals and terminal_id in self.terminals[project_name]:
            del self.terminals[project_name][terminal_id]

        # Remove callback
        if terminal_id in self.output_callbacks:
            del self.output_callbacks[terminal_id]

        # Close session
        self._close_session(session)

        return True

    def get_terminal(self, project_name: str, terminal_id: str) -> Optional["TerminalSession"]:
        """Return the running TerminalSession for (project, id), or None."""
        return self.terminals.get(project_name, {}).get(terminal_id)

    def register_output_callback(self, terminal_id: str, callback: Callable):
        """
        Register callback for terminal output.

        Args:
            terminal_id: Terminal ID
            callback: Callback function (terminal_id, data) -> None
        """
        self.output_callbacks[terminal_id] = callback
        logger.debug(f"Registered output callback for terminal {terminal_id}")

    def unregister_output_callback(self, terminal_id: str):
        """
        Unregister output callback.

        Args:
            terminal_id: Terminal ID
        """
        if terminal_id in self.output_callbacks:
            del self.output_callbacks[terminal_id]
            logger.debug(f"Unregistered output callback for terminal {terminal_id}")

    def _get_session(self, terminal_id: str) -> Optional[TerminalSession]:
        """
        Get terminal session by ID.

        Args:
            terminal_id: Terminal ID

        Returns:
            TerminalSession or None
        """
        for project_terminals in self.terminals.values():
            if terminal_id in project_terminals:
                return project_terminals[terminal_id]
        return None

    def get_project_terminals(self, project_name: str) -> list[str]:
        """
        Get all terminal IDs for a project.

        Args:
            project_name: Project name

        Returns:
            List of terminal IDs
        """
        if project_name not in self.terminals:
            return []
        return list(self.terminals[project_name].keys())

    async def cleanup_project_terminals(self, project_name: str):
        """
        Close all terminals for a project.

        Args:
            project_name: Project name
        """
        if project_name not in self.terminals:
            return

        terminal_ids = list(self.terminals[project_name].keys())
        logger.info(f"Cleaning up {len(terminal_ids)} terminals for project {project_name}")

        for term_id in terminal_ids:
            await self.close_terminal(term_id)

    async def cleanup_all(self):
        """Close all terminals."""
        logger.info("Cleaning up all terminals")
        project_names = list(self.terminals.keys())
        for project_name in project_names:
            await self.cleanup_project_terminals(project_name)

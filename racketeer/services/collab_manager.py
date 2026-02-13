from racketeer.services import file_service


class CollabManager:
    """
    Tracks the authoritative document state for every open file.

    document_states: Dict[str, {"version": int, "initial_contents": str, "history": list[dict]}]
    cursors:         Dict[str, Dict[str, dict]]   # file_key -> {user_id -> cursor_info}
    """

    def __init__(self):
        self.document_states = {}
        self.cursors = {}

    def get_or_create_doc(
        self, project_name: str, file_path: str, initial_content: str
    ) -> dict:
        """Return {version, doc, history}. Creates entry if not present."""
        file_key = f"{project_name}:{file_path}"

        # Entry is already present; just return it
        if file_key in self.document_states:
            return self.document_states[file_key]

        # Entry does not yet exist; create and return it
        entry = {"version": 0, "initial_contents": initial_content, "history": []}
        self.document_states[file_key] = entry
        return entry

    def push_updates(
        self,
        project_name: str,
        file_path: str,
        client_version: int,
        updates: list[dict],
    ) -> dict:
        """
        Try to apply updates at client_version.

        Returns {"accepted": True,  "version": new_version}
             or {"accepted": False, "version": current_version, "updates": [missed_updates]}
        """
        file_key = f"{project_name}:{file_path}"

        # 1. Check version
        if client_version <= self.document_states[file_key]["version"]:
            missed_updates = self.document_states[file_key]["history"][client_version:]
            return {
                "accepted": False,
                "version": self.document_states[file_key]["version"],
                "updates": missed_updates,
            }

        # 3. Update history to include updates
        self.document_states[file_key]["history"].extend(updates)

        # 4. Update version number
        self.document_states[file_key]["version"] += len(updates)

        # 5. Return
        return {"accepted": True, "version": self.document_states[file_key]["version"]}

    def get_updates_since(
        self, project_name: str, file_path: str, version: int
    ) -> list:
        """Return all history entries after `version`."""
        file_key = f"{project_name}:{file_path}"
        history = self.document_states[file_key]["history"]
        return history[version:]

    def update_cursor(
        self, project_name: str, file_path: str, user_id: str, cursor_info: dict
    ):
        """Store/update a user's cursor position for a file."""
        file_key = f"{project_name}:{file_path}"
        if file_key not in self.cursors:
            self.cursors[file_key] = {}
        self.cursors[file_key][user_id] = cursor_info

    def remove_cursor(self, project_name: str, file_path: str, user_id: str):
        """Remove a user's cursor (they closed the file or disconnected)."""
        file_key = f"{project_name}:{file_path}"
        del self.cursors[file_key][user_id]

    def get_cursors(self, project_name: str, file_path: str) -> dict:
        """Return all active cursors for a file."""
        file_key = f"{project_name}:{file_path}"
        return self.cursors.get(file_key, {})

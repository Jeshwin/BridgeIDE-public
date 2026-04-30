def apply_changes(doc: str, changes: list) -> str:
    """Apply a serialised CodeMirror ChangeSet to a document string.

    The ChangeSet toJSON() format is a flat array where each element is:
      - int N          → retain N characters
      - [delCount, *lines] → delete delCount chars, insert "\\n".join(lines)

    Raises ValueError if the ChangeSet's input length does not equal len(doc),
    which signals the change was generated against a divergent document state.
    """
    pos = 0
    result = []
    for section in changes:
        if isinstance(section, int):
            if pos + section > len(doc):
                raise ValueError(
                    f"retain {section} at pos {pos} exceeds doc length {len(doc)}"
                )
            result.append(doc[pos : pos + section])
            pos += section
        elif isinstance(section, list):
            deleted = section[0]
            if pos + deleted > len(doc):
                raise ValueError(
                    f"delete {deleted} at pos {pos} exceeds doc length {len(doc)}"
                )
            pos += deleted
            if len(section) > 1:
                result.append("\n".join(section[1:]))
    if pos != len(doc):
        raise ValueError(
            f"ChangeSet input length {pos} does not match doc length {len(doc)}"
        )
    return "".join(result)


class CollabManager:
    """
    Tracks the authoritative document state for every open file.

    document_states: Dict[str, {"version": int, "doc": str, "history": list[dict]}]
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
        entry = {"version": 0, "doc": initial_content, "history": []}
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
        if file_key not in self.document_states:
            return {"accepted": False, "resync": True}
        state = self.document_states[file_key]

        # 1. Check version — reject only if client is strictly behind
        if client_version < state["version"]:
            return {
                "accepted": False,
                "version": state["version"],
                "updates": state["history"][client_version:],
            }

        # 2. Apply each update's changes to the running document.
        # If any update's input length doesn't match the current doc, the
        # client's view has diverged — signal a full resync rather than
        # silently corrupting state.
        doc = state["doc"]
        try:
            for update in updates:
                doc = apply_changes(doc, update["changes"])
        except ValueError:
            return {"accepted": False, "resync": True}

        state["doc"] = doc

        # 3. Update history to include updates
        state["history"].extend(updates)

        # 4. Update version number
        state["version"] += len(updates)

        # 5. Return
        return {"accepted": True, "version": state["version"]}

    def get_doc(self, project_name: str, file_path: str) -> str:
        """Return the current document text."""
        file_key = f"{project_name}:{file_path}"
        return self.document_states[file_key]["doc"]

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

"""Yjs CRDT collaborative editing manager using pycrdt."""

from typing import Dict, Any
from pycrdt import Doc, Text


class YjsCollabManager:
    """Tracks Yjs document state and awareness for every open file."""

    def __init__(self):
        self._docs: Dict[str, Doc] = {}              # file_key -> Y.Doc
        self._awareness: Dict[str, Dict[str, Any]] = {}  # file_key -> {client_id -> state}

    def _key(self, project_name: str, file_path: str) -> str:
        return f"{project_name}:{file_path}"

    def open_file(self, project_name: str, file_path: str, initial_content: str) -> bytes:
        """Get or create a Y.Doc for this file. Returns the full state update bytes."""
        key = self._key(project_name, file_path)
        if key not in self._docs:
            doc = Doc()
            text = doc.get("content", type=Text)
            with doc.transaction():
                text += initial_content
            self._docs[key] = doc
        return bytes(self._docs[key].get_update())

    def apply_update(self, project_name: str, file_path: str, update: bytes) -> str:
        """Apply a Yjs binary update to the document. Returns the current text content."""
        key = self._key(project_name, file_path)
        doc = self._docs[key]
        doc.apply_update(update)
        return str(doc.get("content", type=Text))

    def get_content(self, project_name: str, file_path: str) -> str:
        """Return the current document text."""
        key = self._key(project_name, file_path)
        return str(self._docs[key].get("content", type=Text))

    def has_doc(self, project_name: str, file_path: str) -> bool:
        return self._key(project_name, file_path) in self._docs

    def update_awareness(
        self, project_name: str, file_path: str, client_id: str, state: Any
    ) -> None:
        key = self._key(project_name, file_path)
        if key not in self._awareness:
            self._awareness[key] = {}
        self._awareness[key][client_id] = state

    def remove_awareness(self, project_name: str, file_path: str, client_id: str) -> None:
        key = self._key(project_name, file_path)
        self._awareness.get(key, {}).pop(client_id, None)

    def get_awareness(self, project_name: str, file_path: str) -> Dict[str, Any]:
        key = self._key(project_name, file_path)
        return dict(self._awareness.get(key, {}))

    def remove_client(self, project_name: str, file_path: str, client_id: str) -> None:
        self.remove_awareness(project_name, file_path, client_id)


# Keep the old name available so existing imports in main.py don't break immediately
CollabManager = YjsCollabManager

# Live Share Plan — Full OT Collaborative Editing

**Status:** Proposed
**Relates to:** [architecture-plan.md](./architecture-plan.md)

---

## Problem

Two users opening the same project currently silently overwrite each other's changes — last `updateFile` socket emit wins. There is no cursor presence, no conflict resolution, and no user identity on the socket layer.

## Goals

1. **Real-time co-editing** — both users see each other's keystrokes as they happen
2. **Cursor presence** — colored cursor widgets showing each collaborator's position and name
3. **No data loss** — simultaneous edits converge correctly via Operational Transformation
4. **User identity** — cursors are attributed to real users via the existing JWT auth system
5. **Cross-file awareness** — if a user has a file open that another person is editing, they see the changes

---

## Architecture

```
User A (CodeEditor)          User B (CodeEditor)
  │  pushUpdates(updates)       │
  ▼                             ▼
Racketeer WebSocketAdapter  ←→  (broadcasts to all peers watching same file)
  │
  ├── CollabManager (new, in-memory)
  │     document_states: { "ProjectName:file.py": {version, doc, history} }
  │     cursors:         { "ProjectName:file.py": { user_id: {anchor, head, color, name} } }
  └── decode JWT on connect → user_id, display_name stored per sid
```

### Core Protocol — `@codemirror/collab` (already installed: `^6.1.1`)

1. Client initialises the `collab({version, clientID})` extension.
2. On local edit, client sends `pushUpdates({file_path, version, updates[]})`.
3. Server applies the updates if `version` matches current, persists to disk, and broadcasts `pullUpdates` to peers.
4. If `version` is stale, server returns the missed updates; client rebases with `rebaseUpdates` and retries.
5. Cursor position is broadcast separately via `cursorUpdate` events.

---

## New Socket Events

| Direction | Event | Payload |
|-----------|-------|---------|
| Client → Server | `openFile` | `{file_path}` → `{version, doc, cursors}` |
| Client → Server | `pushUpdates` | `{file_path, version, updates[]}` → `{accepted, version, updates?}` |
| Client → Server | `cursorUpdate` | `{file_path, anchor, head}` |
| Server → Client | `pullUpdates` | `{file_path, version, updates[]}` |
| Server → Client | `cursorUpdate` | `{file_path, user_id, display_name, color, anchor, head}` (null anchor/head = user left) |

---

## Files to Create / Modify

### New: `racketeer/services/collab_manager.py`

In-memory per-file document state manager. No external dependencies.

```python
class CollabManager:
    """
    Tracks the authoritative document state for every open file.

    document_states: Dict[str, {"version": int, "doc": str, "history": list[dict]}]
    cursors:         Dict[str, Dict[str, dict]]   # file_key -> {user_id -> cursor_info}
    """

    def get_or_create_doc(self, project_name: str, file_path: str, initial_content: str) -> dict:
        """Return {version, doc, history}. Creates entry if not present."""

    def push_updates(self, project_name: str, file_path: str, client_version: int, updates: list) -> dict:
        """
        Try to apply updates at client_version.

        Returns {"accepted": True,  "version": new_version}
             or {"accepted": False, "version": current_version, "updates": [missed_updates]}
        """

    def get_updates_since(self, project_name: str, file_path: str, version: int) -> list:
        """Return all history entries after `version`."""

    def update_cursor(self, project_name: str, file_path: str, user_id: str, cursor_info: dict):
        """Store/update a user's cursor position for a file."""

    def remove_cursor(self, project_name: str, file_path: str, user_id: str):
        """Remove a user's cursor (they closed the file or disconnected)."""

    def get_cursors(self, project_name: str, file_path: str) -> dict:
        """Return all active cursors for a file."""
```

File key format: `f"{project_name}:{file_path}"`.
Updates stored as raw JSON-serializable dicts (the `changes` array from `@codemirror/collab`).

---

### Modified: `racketeer/adapters/websocket_adapter.py`

**On connect** — decode JWT from socket.io `auth.token`:
```python
async def connect(sid, environ, auth):
    token = (auth or {}).get("token", "")
    payload = decode_token(token)   # from doorman/auth_jwt.py logic, replicated in racketeer
    if not payload:
        return False  # reject connection
    user_id = payload["sub"]
    display_name = payload.get("display_name") or payload.get("email", "Unknown")
    color = _deterministic_color(user_id)   # hash user_id → one of N preset hex colors
    self.socket_users[sid] = {"user_id": user_id, "display_name": display_name, "color": color}
    ...
```

New state tracked in adapter:
```python
self.socket_users: Dict[str, dict]   # sid -> {user_id, display_name, color}
self.socket_files: Dict[str, set]    # file_key -> set of sids watching that file
self.sid_open_files: Dict[str, set]  # sid -> set of file_keys opened by this sid
```

New event handlers to add:
- `openFile(sid, data)` — load file, register in collab_manager, add to socket_files, return `{version, doc, cursors}`
- `pushUpdates(sid, data)` — apply via collab_manager, persist to disk, broadcast `pullUpdates` to peers
- `cursorUpdate(sid, data)` — store cursor, broadcast to peers in socket_files[file_key]

**On disconnect** — remove sid from all socket_files entries, broadcast cursor removal to peers.

**Import** `decode_token` from a shared util or duplicate the JWT decode logic (racketeer doesn't currently import from doorman — keep services independent, just copy the decode function and use the shared `DOORMAN_SECRET_KEY` env var).

---

### Modified: `racketeer/main.py`

```python
from racketeer.services.collab_manager import CollabManager

collab_manager = CollabManager()

adapter = WebSocketAdapter(
    sio=sio,
    container_service=container_service,
    file_service=file_service,
    terminal_service=terminal_service,
    project_registry=project_registry,
    collab_manager=collab_manager,   # new param
)
```

---

### Modified: `frontend/src/app/(ide)/codespace/page.tsx`

1. Pass JWT as socket.io `auth` param:
```typescript
import { getAccessToken } from "@/lib/auth";

const newSocket = io(`http://localhost:3333`, {
    query: { project: projectName },
    auth: { token: getAccessToken() },
});
```

2. Fetch the current user (use existing `useUser()` hook) and pass into `ProjectProvider`.

---

### Modified: `frontend/src/components/codespace/projectContext.tsx`

Add `user?: AuthUser` to the context type so `CodeEditor` can read the current user's ID for use as the `collab()` `clientID`.

```typescript
import { AuthUser } from "@/hooks/use-user";

export const ProjectContext = createContext<{
    projectName: string;
    socket?: Socket;
    user?: AuthUser;
}>({ projectName: "TheRoost" });
```

---

### Modified: `frontend/src/components/codespace/codemirror/codeEditor.tsx`

Replace the current `getFileContents` / `updateFile` pattern with the collab protocol.

**Key changes:**
1. On mount: emit `openFile({file_path})` → receive `{version, doc, cursors}`.
2. Switch from `@uiw/react-codemirror`'s `onChange` prop to a direct `EditorView` with an `updateListener` extension so we can inspect transactions precisely.
3. Use `sendableUpdates(state)` from `@codemirror/collab` to detect unsent changes.
4. Emit `pushUpdates({file_path, version, updates})` when there are sendable updates.
5. On ack: if `accepted`, confirm with `receiveUpdates(state, [])`. If not accepted, apply `receiveUpdates(state, missedUpdates)` and retry.
6. On `pullUpdates` event from server: dispatch `receiveUpdates` to the view.
7. On cursor/selection transaction: emit `cursorUpdate({file_path, anchor, head})`.
8. On `cursorUpdate` event from server: dispatch `setCursorEffect` / `removeCursorEffect` to the view.

**Imports already in the file** (not yet used):
```typescript
import { Update, rebaseUpdates } from "@codemirror/collab";
```
These will now be used.

---

### New: `frontend/src/components/codespace/codemirror/remoteCursors.ts`

A CodeMirror extension module for rendering remote user cursors.

```typescript
// State effects
export const setCursorEffect   // (user_id, anchor, head, color, display_name)
export const removeCursorEffect  // (user_id)

// The StateField<DecorationSet> that reacts to the effects
export const remoteCursorsField

// Convenience: bundle of [remoteCursorsField] to spread into extensions[]
export const remoteCursors
```

Rendering: each remote cursor is a `Decoration.widget` at the cursor's `head` position — a thin colored vertical bar (1–2px wide, line-height tall) with a small color-matched label above it showing `display_name`. Can be implemented as a DOM widget class.

---

## Implementation Order

1. **`collab_manager.py`** — pure Python, no dependencies, easiest to test in isolation
2. **`websocket_adapter.py`** — JWT decode on connect + new collab events + peer broadcasting
3. **`racketeer/main.py`** — wire up `CollabManager`
4. **`remoteCursors.ts`** — pure frontend CodeMirror extension, no socket needed to test layout
5. **`codeEditor.tsx`** — collab protocol + emit/receive logic + cursor dispatch
6. **`page.tsx`** + **`projectContext.tsx`** — JWT auth param + user in context

---

## Key Dependencies

| Package | Already installed? | Purpose |
|---------|-------------------|---------|
| `@codemirror/collab` | ✅ `^6.1.1` | OT update types + `sendableUpdates`, `receiveUpdates`, `rebaseUpdates` |
| `@codemirror/state` | ✅ `^6.4.1` | `StateField`, `StateEffect`, `EditorState` |
| `@codemirror/view` | ✅ (via react-codemirror) | `EditorView`, `Decoration`, `WidgetType` |
| `pyjwt` | ✅ (used in doorman) | JWT decode in racketeer — add to racketeer requirements |

---

## Environment Variables

Racketeer needs access to the JWT secret to verify tokens. The same variable already used in doorman:

```env
DOORMAN_SECRET_KEY=<secret>
DOORMAN_JWT_ALGORITHM=HS256   # default
```

Both are already in `docker-compose.yml` for the doorman service — add them to the racketeer service environment as well.

---

## Verification Checklist

| Test | Expected Result |
|------|----------------|
| Open same file in two tabs | Both see current content immediately |
| Type in tab A | Characters appear in tab B in real time |
| Type in both tabs simultaneously | Both edits preserved, no data loss |
| Tab A cursor position | Visible as colored widget in tab B |
| Tab A closes file/disconnects | Cursor widget disappears from tab B |
| Connect with no/invalid JWT | Socket connection rejected |
| File written to disk | On-disk file matches collaborative state after every accepted update |

---

## Notes & Trade-offs

- **In-memory state**: `CollabManager` holds document state in RAM. On racketeer restart, the in-memory state is lost — clients will re-open files and reload from disk. This is acceptable for the initial implementation.
- **Disk persistence**: every accepted update batch is written to disk via `file_service.write_file`. This means the on-disk file is always up-to-date, so a restart is non-destructive.
- **History unbounded**: update history grows indefinitely per file key. For production, history should be trimmed once all connected clients have acknowledged a version (out of scope for now).
- **`updateFile` event**: kept as-is for any non-collab write paths that may be added in future. In practice, `codeEditor.tsx` will no longer emit it.

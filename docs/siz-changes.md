# BridgeIDE: Six-Feature Implementation Plan
**For use in a future Claude Code session. This document is self-contained.**

---

## Project Overview

**BridgeIDE** is a web-based IDE for university CS education. Students and instructors connect to a shared coding environment through a browser-based IDE. The platform integrates with Canvas LMS for course/assignment management.

**Current deployment:** Single EC2 instance running all services via Docker Compose.

**Repo root:** `/home/jeshwinprince/Programming/BridgeIDE`

---

## Architecture Summary

### Microservices (all Python 3.11 + aiohttp)

| Service | Port | Purpose |
|---------|------|---------|
| **Doorman** | 3334 | Auth, Canvas OAuth2, JWT tokens |
| **Foundry** | 3335 | Project/environment creation, Docker image building |
| **Racketeer** | 3333 | Container orchestration, WebSocket live-share, terminal sessions, file I/O |
| **Frontend** | 3000 | Next.js 16 + React 18 + CodeMirror 6 + Xterm.js |
| **PostgreSQL** | 5432 | Unified DB (users, sessions, projects, environments) |
| **Redis** | 6379 | Container state, idle TTL, project ownership tracking |

### Key Frontend Libraries
- **CodeMirror 6** — code editor (currently uses `@codemirror/collab` for OT-based collab)
- **Socket.IO client 4.7** — real-time communication with Racketeer
- **react-layman** — tab/window layout management
- **cmdk** — command palette component (already installed as `command.tsx`)
- **Xterm.js** — terminal emulation

### Key File Paths

**Frontend:**
- `frontend/src/app/(ide)/codespace/page.tsx` — main codespace entry point, socket setup, `lockedPaths`
- `frontend/src/components/codespace/codemirror/collabExtension.ts` — OT collab plugin (to be replaced)
- `frontend/src/components/codespace/codemirror/remoteCursors.ts` — `setCursorEffect`, `removeCursorEffect` (keep as-is)
- `frontend/src/components/codespace/navbar/navbar.tsx` — header with search bar (to be replaced with command palette)
- `frontend/src/components/codespace/projectStructureProvider.tsx` — file tree state management (Context + useReducer)
- `frontend/src/components/codespace/directorytree/` — file explorer components, `toolBar.tsx`, `searchBar.tsx`, `utils.ts`
- `frontend/src/components/codespace/cloudshell/cloudShell.tsx` — Xterm.js terminal
- `frontend/src/components/ui/command.tsx` — CommandDialog from cmdk (already available)
- `frontend/src/components/codespace/projectContext.tsx` — `socket`, `isInstructor`, `hasTestScript`, `lockedPaths`

**Racketeer:**
- `racketeer/adapters/websocket_adapter.py` — all Socket.IO event handlers (the main file to change)
- `racketeer/services/collab_manager.py` — OT collab state management (full rewrite)
- `racketeer/services/container_service.py` — Docker exec, start/stop, resize
- `racketeer/services/container_lifecycle.py` — container start/stop lifecycle
- `racketeer/services/file_service.py` — file read/write/create/delete/move/grep in containers
- `racketeer/services/terminal_service.py` — PTY session management
- `racketeer/services/idle_monitor.py` — stops idle containers
- `racketeer/main.py` — service initialization
- `racketeer/requirements.txt` — Python dependencies

**Infrastructure:**
- `docker-compose.yml` — all service definitions
- `.env` / `.env.example` — environment variables
- `deploy.sh` — EC2 deployment script
- `.github/workflows/deploy.yml` — CI/CD
- `db/init.sql` — database schema

---

## Current State of Key Systems (Before Changes)

### Collab (OT-based, to be replaced)
- Frontend: `collabExtension.ts` uses `@codemirror/collab` (sendableUpdates, receiveUpdates, getSyncedVersion)
- Socket.IO events: `pushUpdates` (client→server), `pullUpdates` (server→clients), `cursorUpdate`, `removeCursor`
- Backend: `CollabManager` maintains `{version, doc: str, history: [updates]}` per file, applies CodeMirror ChangeSet JSON format
- File persistence: after each accepted push, writes file to container disk via `file_service.write_file()`

### File Explorer
- Populated on connect via `getProjectStructure` Socket.IO event → `find . -printf "%y\t%p\n"` in container
- Updates only on explicit user actions (add/delete/rename via UI); terminal-created files not reflected

### User Model in Containers
- Students exec as `runner` user
- Instructors currently exec as `root` — overly permissive, a security concern

### Read-Only Files
- `lockedPaths` in frontend: populated from environment `file_structure` metadata (entries with `locked: true`)
- Frontend shows lock icons, disables rename/delete buttons
- Backend rejects project-level read-only (due-date expiry) for all writes
- **Gap**: file-level locked paths NOT enforced on backend; editor is still editable client-side

### Command Palette
- Navbar has a `<Input>` search bar that only sets local `searchTerm` state — does nothing

### Exec User Assignment (websocket_adapter.py)
```python
exec_user = "root" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"
```
This pattern appears in: `openFile`, `pushUpdates`, `getProjectStructure`, `addItem`, `moveItem`, `deleteItem`, `duplicateItem`, `connectTerminal`, `runScript`.

---

## Session Design Decisions Made

1. **ELB cross-node routing**: Use WebSocket proxy via Server B (Server B transparently proxies to Server A). Requires Redis-based project ownership registry.
2. **Yjs transport**: Keep Socket.IO. New binary events (`yjs-update`, `yjs-awareness`) sent as Socket.IO binary frames. No separate y-websocket connection.
3. **Text search scope**: Both filename search (client-side) AND content search (grep in container via new `searchFiles` Socket.IO event).
4. **Live file tree**: Event-driven, not polling. Server caches last known tree snapshot; emits `fileTreeUpdate` only when the tree actually changed. Triggered by: (a) terminal output arriving (debounced 1s), (b) explicit file mutations (immediate).

---

## Feature 1: AWS RDS Migration

### What Changes

**`docker-compose.yml`:**
- Remove the entire `db:` service block
- Remove `db-data:` from the `volumes:` section
- Remove `depends_on: db` from doorman, foundry, racketeer
- Update all three `*_DATABASE_URL` env vars to use `${DB_HOST}` instead of hardcoded `db`:
  - `DOORMAN_DATABASE_URL=postgresql://${DB_USER}:${DB_PASSWORD}@${DB_HOST}:${DB_PORT:-5432}/${DB_NAME}`
  - `FOUNDRY_DATABASE_URL=postgresql://${DB_USER}:${DB_PASSWORD}@${DB_HOST}:${DB_PORT:-5432}/${DB_NAME}`
  - `RACKETEER_DATABASE_URL=postgresql://${DB_USER}:${DB_PASSWORD}@${DB_HOST}:${DB_PORT:-5432}/${DB_NAME}`
- Remove local `redis:` service block
- Change `RACKETEER_REDIS_URL=redis://redis:6379` to `RACKETEER_REDIS_URL=${REDIS_URL}`

**`.env` / `.env.example`:**
Add these new variables:
```
DB_HOST=<rds-endpoint>.rds.amazonaws.com
DB_PORT=5432
REDIS_URL=redis://<elasticache-endpoint>:6379
RACKETEER_SERVER_ADDR=<this-ec2-private-ip>:3333
```

**`DEPLOYMENT.md`:** Add RDS setup instructions (create RDS PostgreSQL 16, run `db/init.sql` manually, security groups EC2→RDS port 5432). Add ElastiCache Redis setup instructions.

**No changes needed to:** service application code (doorman, foundry, racketeer Python code), CI/CD (just runs docker compose), nginx config.

---

## Feature 2: AWS ALB Multi-Server Container Routing

### Architecture
- Multiple EC2 instances each run the full docker-compose stack (without db and redis, which are AWS-managed)
- AWS Application Load Balancer with sticky sessions (AWSALB cookie, 86400s) in front
- Shared ElastiCache Redis tracks container ownership
- Shared RDS for all database state

### Redis Schema Additions
- `node:{node_id}:addr` → `{ip}:{port}` — each node registers on startup, refreshed by heartbeat
- `project:{name}:owner` → `{node_id}` — claimed atomically via `SET NX EX 86400` when container starts

### Changes to `racketeer/adapters/websocket_adapter.py`

In the `connect` handler, after JWT validation and before starting the container, add:
```python
async def _claim_or_proxy(self, sid, project_name):
    node_id = settings.node_id
    # Atomically claim ownership
    claimed = await redis_store.claim_project(project_name, node_id, ttl=86400)
    if claimed:
        return  # This node owns the container, proceed normally
    # Another node owns it — find their address and proxy
    owner_node = await redis_store.get_project_owner(project_name)
    owner_addr = await redis_store.get_node_addr(owner_node)
    await self._proxy_connection(sid, owner_addr)
```

Add `_proxy_connection(sid, target_addr)`:
- Open a WebSocket connection to `target_addr` using `aiohttp.ClientSession.ws_connect()`
- Relay all incoming Socket.IO frames from `sid` to the proxy target, and vice versa
- Store proxy mapping: `self._proxied_sids: Dict[str, aiohttp.ClientWebSocketResponse]`

On `disconnect`: if this node is owner and no more sids for that project, `DEL project:{name}:owner`

### Changes to `racketeer/services/container_service.py` (or `container_lifecycle.py`)
Add `register_node(node_id, addr)` called at startup and refreshed by heartbeat:
- Sets `node:{node_id}:addr {addr}` in Redis with TTL

### Changes to `racketeer/main.py`
On startup: `await container_service.register_node(settings.node_id, settings.server_addr)`

---

## Feature 3: Yjs CRDT Collab

### Frontend Changes

**Install:**
```bash
cd frontend && npm install yjs y-codemirror.next
```

**`frontend/src/components/codespace/codemirror/collabExtension.ts`** — full rewrite:

Remove all `@codemirror/collab` imports. New implementation:

```typescript
import * as Y from "yjs";
import { yCollab } from "y-codemirror.next";
import { Awareness } from "y-protocols/awareness";
import { Socket } from "socket.io-client";
import { setCursorEffect, removeCursorEffect } from "./remoteCursors";

export function collabExtension(
    filePath: string,
    initialDoc: Uint8Array,  // Full Yjs state from server
    socket: Socket,
    userId: string,
    displayName: string,
    color: string,
    isReadOnly: boolean
): Extension {
    const ydoc = new Y.Doc();
    const ytext = ydoc.getText("content");
    const awareness = new Awareness(ydoc);

    // Apply initial server state
    Y.applyUpdate(ydoc, initialDoc);

    // Set local user awareness
    awareness.setLocalStateField("user", { id: userId, name: displayName, color });
    awareness.setLocalStateField("cursor", null);

    // Listen for Yjs updates from server → apply to local doc
    socket.on("yjs-update", (data: { file_path: string; update: number[] }) => {
        if (data.file_path !== filePath) return;
        Y.applyUpdate(ydoc, new Uint8Array(data.update));
    });

    // Send local Yjs updates to server
    ydoc.on("update", (update: Uint8Array) => {
        socket.emit("yjs-update", filePath, Array.from(update));
    });

    // Awareness: receive remote cursors
    socket.on("yjs-awareness", (data: { file_path: string; client_id: string; state: any }) => {
        if (data.file_path !== filePath) return;
        if (data.state?.cursor) {
            // dispatch setCursorEffect using existing remoteCursors infrastructure
        }
    });
    socket.on("yjs-awareness-remove", (data: { file_path: string; client_id: string }) => {
        if (data.file_path !== filePath) return;
        // dispatch removeCursorEffect
    });

    // Send local cursor changes
    awareness.on("change", () => {
        const cursor = awareness.getLocalState()?.cursor;
        socket.emit("yjs-awareness", filePath, { cursor });
    });

    const extensions = [yCollab(ytext, awareness)];
    if (isReadOnly) extensions.push(EditorState.readOnly.of(true));
    return extensions;
}
```

**Socket.IO events (replacing pushUpdates/pullUpdates):**

| Direction | Event | Payload |
|-----------|-------|---------|
| Server → Client (on openFile) | `yjs-init` | `{file_path, doc: number[], awareness: object[]}` |
| Client → Server | `yjs-update` | `(filePath, update: number[])` |
| Server → Clients | `yjs-update` | `{file_path, update: number[]}` |
| Client → Server | `yjs-awareness` | `(filePath, state: {cursor: {anchor, head}})` |
| Server → Clients | `yjs-awareness` | `{file_path, client_id, state}` |
| Server → Clients | `yjs-awareness-remove` | `{file_path, client_id}` |

### Backend Changes

**`racketeer/requirements.txt`:** Add `pycrdt`

**`racketeer/services/collab_manager.py`** — full rewrite:

```python
from pycrdt import Doc, Text

class YjsCollabManager:
    def __init__(self):
        self.docs: Dict[str, Doc] = {}       # file_key -> Y.Doc
        self.awareness: Dict[str, Dict] = {} # file_key -> {client_id -> state}

    def open_file(self, project_name, file_path, initial_content) -> bytes:
        file_key = f"{project_name}:{file_path}"
        if file_key not in self.docs:
            doc = Doc()
            text = doc.get("content", type=Text)
            text += initial_content
            self.docs[file_key] = doc
        return bytes(self.docs[file_key].get_update())

    def apply_update(self, project_name, file_path, update_bytes) -> str:
        file_key = f"{project_name}:{file_path}"
        doc = self.docs[file_key]
        doc.apply_update(bytes(update_bytes))
        return str(doc.get("content", type=Text))

    def get_content(self, project_name, file_path) -> str:
        file_key = f"{project_name}:{file_path}"
        return str(self.docs[file_key].get("content", type=Text))

    # Awareness methods (same interface as old CollaManager cursors)
    def update_awareness(self, project_name, file_path, client_id, state): ...
    def remove_awareness(self, project_name, file_path, client_id): ...
    def get_awareness(self, project_name, file_path) -> dict: ...
```

**`racketeer/adapters/websocket_adapter.py`** — update handlers:
- Remove `pushUpdates` handler entirely
- Update `openFile`: call `yjs_collab_manager.open_file()` → emit `yjs-init` with initial doc state + current awareness
- Add `yjs-update` handler:
  ```python
  @sio.event
  async def yjs_update(sid, file_path, update):
      project_name = self.socket_projects[sid]
      # Check locked path enforcement (Feature 6)
      if file_path in self._locked_paths.get(project_name, set()):
          if not self.socket_users[sid].get("is_teacher"):
              return  # reject silently
      # Apply CRDT update
      new_content = self.yjs_collab_manager.apply_update(project_name, file_path, update)
      # Persist to disk
      exec_user = "instructor" if is_teacher else "runner"
      await self.file_service.write_file(project_name, file_path, new_content, exec_user)
      # Broadcast to peers
      file_key = f"{project_name}:{file_path}"
      await self.sio.emit("yjs-update", {"file_path": file_path, "update": list(update)},
                          room=file_key, skip_sid=sid)
  ```
- Add `yjs-awareness` handler: store state, broadcast to peers
- On `disconnect`: broadcast `yjs-awareness-remove` for that client

---

## Feature 4: Live File Explorer Sync

### Problem
Files created/deleted by terminal commands or running scripts don't appear in the file explorer.

### Solution: Event-Driven Server Emit with Snapshot Diff

No polling loop. The server emits `fileTreeUpdate` only when the tree actually changes.

**`racketeer/adapters/websocket_adapter.py`:**

Add to `WebSocketAdapter.__init__`:
```python
self._tree_refresh_timers: Dict[str, asyncio.TimerHandle] = {}
self._last_known_structure: Dict[str, list] = {}
```

Add method:
```python
async def _emit_file_tree_update(self, project_name: str):
    result = await self.file_service.get_project_structure(project_name, "runner")
    if not result["success"]:
        return
    new_structure = result["data"]
    if new_structure != self._last_known_structure.get(project_name):
        self._last_known_structure[project_name] = new_structure
        await self.sio.emit("fileTreeUpdate", new_structure, room=project_name)

def _schedule_tree_refresh(self, project_name: str):
    loop = asyncio.get_event_loop()
    if project_name in self._tree_refresh_timers:
        self._tree_refresh_timers[project_name].cancel()
    handle = loop.call_later(1.0, lambda: asyncio.ensure_future(
        self._emit_file_tree_update(project_name)
    ))
    self._tree_refresh_timers[project_name] = handle
```

Call `_schedule_tree_refresh(project_name)` from:
- Wherever `terminalOutput` is relayed to the frontend (after each terminal output chunk)
- At the end of successful `addItem`, `deleteItem`, `moveItem`, `duplicateItem` handlers (call `_emit_file_tree_update` immediately instead of scheduling, since we know something changed)

On `disconnect`: cancel the timer for that project if no more clients remain:
```python
if project_name not in [p for p in self.socket_projects.values() if p != project_name]:
    if project_name in self._tree_refresh_timers:
        self._tree_refresh_timers[project_name].cancel()
```

**`frontend/src/components/codespace/projectStructureProvider.tsx`:**

In the socket `useEffect`, add:
```typescript
socket.on("fileTreeUpdate", (structure: string[]) => {
    projectStructureDispatch({ type: "setStructure", structure });
});
```

Add `setStructure` to the reducer:
```typescript
case "setStructure":
    return { ...state, projectStructure: parseStructure(action.structure) };
```
(Use the same parsing logic as the initial `getProjectStructure` response)

---

## Feature 5: Instructor Permission Model (No More Root)

### Problem
Instructors connect as `root` inside containers, giving unrestricted system access.

### Desired
Instructor = `instructor` unix user with:
- Read/write/execute on `/workspace` (via group membership)
- Read/write/execute on `/bridge/test`
- No broader system access

### Solution: Post-Start Container Setup

**`racketeer/services/container_lifecycle.py`** (or wherever containers are started):

After the container starts and passes its health check, run a setup script **as root** (idempotent):
```python
INSTRUCTOR_SETUP_SCRIPT = """
set -e
id -u instructor >/dev/null 2>&1 || useradd -r -s /bin/bash -m instructor
usermod -aG runner instructor 2>/dev/null || true
chmod -R g+rwX /workspace 2>/dev/null || true
mkdir -p /bridge/test
chown -R instructor:instructor /bridge/test 2>/dev/null || true
chmod -R u+rwx /bridge/test 2>/dev/null || true
"""

await container_service.exec_command(project_name, ["sh", "-c", INSTRUCTOR_SETUP_SCRIPT], user="root")
```

**`racketeer/adapters/websocket_adapter.py`:**

Find and replace ALL occurrences of:
```python
exec_user = "root" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"
```
with:
```python
exec_user = "instructor" if self.socket_users.get(sid, {}).get("is_teacher") else "runner"
```

This affects: `openFile`, Yjs write, `getProjectStructure`, `addItem`, `moveItem`, `deleteItem`, `duplicateItem`, `connectTerminal`, `runScript` — every place that derives `exec_user`.

---

## Feature 6: Read-Only File Enforcement

### Problem
Files marked `locked: true` in the environment definition are not enforced at the backend write level. Students can edit locked files via the collab protocol. Instructors writing as `root` (fixed in Feature 5) bypassed Unix permissions anyway.

### Solution: Backend Locked Path Cache + Frontend Editor ReadOnly

**`racketeer/adapters/websocket_adapter.py`:**

Add:
```python
self._locked_paths: Dict[str, Set[str]] = {}  # project_name -> set of locked file paths
```

On `connect` (after project is identified): fetch locked paths from Foundry:
```python
async def _load_locked_paths(self, project_name: str):
    # GET {FOUNDRY_URL}/project/{project_name}/environment
    # Parse file_structure, recursively collect paths where locked=True
    # Store in self._locked_paths[project_name]
```

In the Yjs `yjs-update` handler (before applying CRDT update):
```python
if file_path in self._locked_paths.get(project_name, set()):
    if not self.socket_users[sid].get("is_teacher"):
        return  # reject — do not apply, do not broadcast
```

This ensures:
- Students cannot write locked files (rejected at backend before CRDT merge)
- Instructors can write locked files (they have `instructor` user permissions on `/workspace`)

**Frontend — `collabExtension.ts`** (in the new Yjs version from Feature 3):

The function signature already includes `isReadOnly: boolean`. Pass:
```typescript
isReadOnly={lockedPaths.has(filePath) && !isInstructor}
```

When `isReadOnly=true`, the extension list includes `EditorState.readOnly.of(true)`, which disables all editor input for the student on that file. This is UI-level protection; backend is the real enforcement.

**Where to wire this up:**
In the CodeMirror editor component (wherever `collabExtension()` is called — find this by searching for `collabExtension(` in the frontend), pass `isLocked` and `isInstructor` from `ProjectContext` and `ProjectStructureContext`.

---

## Updated Critical Files

| File | Change | Feature |
|------|--------|---------|
| `docker-compose.yml` | Remove db service + volume, update DATABASE_URL + REDIS_URL env vars | 1 |
| `.env` / `.env.example` | Add DB_HOST, REDIS_URL, RACKETEER_SERVER_ADDR | 1, 2 |
| `DEPLOYMENT.md` | Add RDS + ElastiCache setup instructions | 1 |
| `racketeer/adapters/websocket_adapter.py` | Cross-node proxy, Yjs events, file tree emit, instructor user, locked path check, searchFiles | 2, 3, 4, 5, 6 |
| `racketeer/services/collab_manager.py` | Full rewrite: pycrdt YjsCollabManager | 3 |
| `racketeer/services/container_service.py` | Redis node registration + project ownership claiming | 2 |
| `racketeer/services/container_lifecycle.py` | Post-start instructor user setup script | 5 |
| `racketeer/services/file_service.py` | Add `search_in_files()` method | Command Palette |
| `racketeer/requirements.txt` | Add `pycrdt` | 3 |
| `racketeer/main.py` | Node registration on startup, heartbeat | 2 |
| `frontend/src/components/codespace/codemirror/collabExtension.ts` | Full rewrite: Yjs + y-codemirror.next + readOnly support | 3, 6 |
| `frontend/src/components/codespace/navbar/navbar.tsx` | Replace Input with CommandPalette trigger | Command Palette |
| `frontend/src/components/codespace/navbar/commandPalette.tsx` | New file: CommandDialog with all commands | Command Palette |
| `frontend/src/components/codespace/projectStructureProvider.tsx` | Add `fileTreeUpdate` socket listener + `setStructure` reducer action | 4 |
| `frontend/package.json` | Add `yjs`, `y-codemirror.next` | 3 |

---

## Command Palette Detail (Feature 3 companion)

**New file: `frontend/src/components/codespace/navbar/commandPalette.tsx`**

Uses `CommandDialog` from `frontend/src/components/ui/command.tsx` (cmdk v1.1.1, already installed).

**Opening:** Click the search bar area OR press `Ctrl+K` (global `useEffect` in navbar).

**Contexts needed:**
- `ProjectContext` → `socket`, `isInstructor`, `hasTestScript`
- `ProjectStructureContext` → `projectStructure`, `setElementCreationState`
- `LaymanContext` → `layoutDispatch`
- Props: `showExplorer`, `setShowExplorer`

**Commands:**

| Group | Command | Action |
|-------|---------|--------|
| Files | (fuzzy search on project tree) | `layoutDispatch({ type: "addTabWithHeuristic", tab: new TabData(name, {path, type: "editor"}) })` |
| Actions | Add File | `setElementCreationState({ showInput: true, itemType: "file" })` |
| Actions | Add Folder | `setElementCreationState({ showInput: true, itemType: "directory" })` |
| Search | Search in files... | Text input → `socket.emit("searchFiles", query, cb)` → show results grouped by file |
| Terminal | New Terminal | `socket.emit("createTerminal", {}, cb)` → `layoutDispatch addTabWithHeuristic` |
| Editor | Toggle Sidebar | `setShowExplorer(!showExplorer)` |
| Scripts | Run Test Script | Same as navbar `handleRunTest()` (only shown when `isInstructor && hasTestScript`) |

**File search:** Recursively flatten `projectStructure` using the fuzzy regex pattern from `directorytree/utils.ts` (pattern: `searchTerm.split("").join(".*")`).

**Text search backend:**
- `racketeer/services/file_service.py`: Add `search_in_files(project_name, query)`:
  ```python
  async def search_in_files(self, project_name, query):
      exit_code, stdout, stderr = await self.container_service.exec_command(
          project_name, ["sh", "-c", f'grep -rn "{query}" /workspace 2>/dev/null || true'],
          user="runner"
      )
      results = []
      for line in stdout.strip().split("\n"):
          parts = line.split(":", 2)
          if len(parts) == 3:
              results.append({"file": parts[0], "line": int(parts[1]), "text": parts[2]})
      return results
  ```
- `racketeer/adapters/websocket_adapter.py`: Add `searchFiles(sid, query, callback)` handler that calls `file_service.search_in_files()` and returns results via callback.

---

## Verification Checklist

### Feature 1 (RDS)
- [ ] Run `docker compose up` with `DB_HOST` pointing to RDS — all services start without a local db container
- [ ] Verify data persists across container restarts

### Feature 2 (ALB Multi-Server)
- [ ] Two racketeer nodes, shared Redis: open same project from two browsers → `docker ps` on both nodes shows only ONE project container (one node proxies to the other)
- [ ] Kill the owning node — verify graceful degradation

### Feature 3 (Yjs)
- [ ] Two browser tabs on same file: edits in one appear in the other in real time
- [ ] Color-coded remote cursors visible
- [ ] Disconnect one tab → its cursor removed from the other
- [ ] File content persisted: `docker exec <container> cat /workspace/<file>` shows latest content

### Feature 4 (Live File Tree)
- [ ] Open terminal, run `touch /workspace/hello.txt` → file appears in explorer within ~1 second
- [ ] Delete file from terminal → disappears from explorer
- [ ] Running a script that creates files → all new files appear

### Feature 5 (Instructor Permissions)
- [ ] Instructor terminal: `whoami` → `instructor` (not `root`)
- [ ] Instructor can read/write files in `/workspace`
- [ ] Instructor can access `/bridge/test`
- [ ] Instructor cannot access `/etc/shadow` or other system paths

### Feature 6 (Read-Only Enforcement)
- [ ] Student opens a locked file → editor is non-editable (greyed out, no cursor)
- [ ] Student attempts to write via DevTools (force-emit `yjs-update`) → backend rejects it
- [ ] Instructor opens same locked file → editor is fully editable, saves persist
- [ ] Unlocked files remain fully editable for students

---

## Implementation Order (Recommended)

1. **Feature 1** (RDS migration) — infrastructure only, no code changes to services
2. **Feature 5** (Instructor user) — simple search-and-replace in adapter + one lifecycle setup call
3. **Feature 4** (Live file tree) — small additions to adapter + frontend provider
4. **Feature 6** (Read-only enforcement) — backend cache + frontend readOnly flag
5. **Feature 3** (Yjs) — largest change; do this after the simpler features are stable
6. **Command Palette** — pure frontend, can be done any time
7. **Feature 2** (ALB/multi-server) — infrastructure + WebSocket proxy; do last as it's the most complex

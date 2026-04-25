# Plan: Security hardening + real environments + instructor tooling

## Context

Four related features that form a coherent security and instructor workflow:

1. **Locked file OS-level enforcement** — files/dirs with `locked: true` in the environment's `file_structure` are genuinely read-only at the OS level. Test scripts in `/bridge/` are completely hidden from students.
2. **Real default environments** — replace DB-only seed stubs with 3 real environments (Python 3.11, C/C++11, Node.js 22) that have actual starter files and built Docker images.
3. **Non-root `runner` user in project containers** — generated images run as `runner` (UID 1000) so file permissions can't be bypassed. Instructors exec as root.
4. **Instructor Test button in the navbar** — a single Test button visible only to instructors, which runs the test script (responsible for building, running, and evaluating student code in one step).

---

## Critical files

| File | Purpose |
|------|---------|
| `foundry/services/image_builder.py` | Dockerfile generation — add `runner` user + locked permissions |
| `racketeer/adapters/websocket_adapter.py` | Socket connect handler — extract `is_teacher` from JWT, thread to services |
| `racketeer/services/file_service.py` | All file ops — pass `user=` to exec |
| `racketeer/services/container_service.py` | `exec_command` already accepts `user` param (line 66) |
| `racketeer/services/terminal_service.py` | Terminal exec — needs `user=` for shell |
| `racketeer/db/db.py` | Add `get_user_is_teacher(pool, user_id)` query |
| `foundry/routes/projects.py` | Add `GET /api/projects/{slug}/environment` endpoint |
| `foundry/routes/environments.py` | Remove run/build file handling; only accept test script |
| `foundry/db/db.py` | Add DB query to fetch environment by project slug |
| `db/init.sql` | Remove empty environment stubs; keep dev users |
| `scripts/seed_environments.py` | New script that calls Foundry API to create + build 3 real envs |
| `docker-compose.yml` | Add `seeder` profile service |
| `frontend/src/components/codespace/projectContext.tsx` | Add `isInstructor`, `scripts`, `lockedPaths` |
| `frontend/src/app/(ide)/codespace/page.tsx` | Fetch `is_teacher` + environment on load |
| `frontend/src/lib/foundry.ts` | Simplify `Scripts`/`ScriptFiles` types; add `getProjectEnvironment(slug)` |
| `frontend/src/lib/auth.ts` | Add `decodeJwtPayload()` to read `is_teacher` from token |
| `frontend/src/components/dashboard/createenvironment.tsx` | Remove build/run script sections; keep only test |
| `frontend/src/components/codespace/navbar/navbar.tsx` | Add Run/Test buttons (instructor only) |
| `frontend/src/components/codespace/directorytree/fileElement.tsx` | Show lock icon, disable write ops for locked files |
| `frontend/src/components/codespace/directorytree/directoryElement.tsx` | Show lock icon for locked directories |
| `frontend/src/components/codespace/directorytree/types.ts` | Ensure `locked` field flows through project structure items |

---

## Part 0: Scripts schema simplification (all layers)

Since only one script type exists (test), remove the `run`/`build` nesting. The `scripts` field becomes flat:

**Old:** `{"test": {"entrypoint": "test.sh"}}`
**New:** `{"entrypoint": "test.sh"}` (or `null`/`{}` if no test script)

### `frontend/src/lib/foundry.ts`

```typescript
// Remove ScriptEntry, ScriptFiles, old Scripts type
export type Scripts = { entrypoint: string } | null;
```

`createEnvironment()` FormData changes:
- Remove `run_files` and `build_files` appends
- Keep only `test_files` (rename key to just `script_files` for clarity, or keep `test_files`)
- `scripts` spec field: pass `JSON.stringify({entrypoint: form.scripts.entrypoint})` (flat object)

### `frontend/src/components/dashboard/createenvironment.tsx`

Form state simplification:
```typescript
// Old: scripts: { build: ScriptFormEntry | null; run: ScriptFormEntry | null; test: ScriptFormEntry | null }
// New:
scripts: { files: File[]; entrypoint: string } | null
```

Remove the Build and Run script UI sections entirely. Keep only the Test script folder picker + entrypoint input. Update submission to use the flat structure.

### `foundry/routes/environments.py`

Remove handling for `run_files` and `build_files` multipart fields. Only process `test_files` (written to `bridge/test/`). Parse `spec.scripts` as flat `{"entrypoint": "..."}`.

### `foundry/services/image_builder.py`

`_generate_dockerfile` and `build_environment_image` changes:
- `bridge_phases` is no longer a list — there's only ever one phase: `test`
- Remove the `for phase in ("run", "build", "test")` loops; handle `test` directly
- `scripts.get("entrypoint")` instead of `scripts.get("test", {}).get("entrypoint")`
- Only copy `bridge/test/` if it exists; chmod only the test entrypoint
- Only set `ENV BRIDGE_TEST_ENTRYPOINT="/bridge/test/{entrypoint}"`

### `db/init.sql`

The existing empty environment stubs already use `scripts = '{}'`; the new schema is backward compatible (empty JSONB still means no test script). No migration needed.

---

## Part 1: `runner` user + locked file permissions (image_builder.py)

### New helper `_locked_permission_lines(file_structure)`

```python
def _locked_permission_lines(file_structure: list[dict]) -> list[str]:
    lines = []
    for item in file_structure:
        if not item.get("locked"):
            continue
        name = item["name"]
        if item.get("type") == "folder":
            # Dir traversable but not writable; all files inside read-only
            lines.append(
                f"RUN chown -R root:root /workspace/{name} "
                f"&& chmod 555 /workspace/{name} "
                f"&& find /workspace/{name} -type f -exec chmod 444 {{}} \\;"
            )
        else:
            lines.append(
                f"RUN chown root:root /workspace/{name} && chmod 444 /workspace/{name}"
            )
    return lines
```

### Updated `_generate_dockerfile` insertion order

After package installs, file copies, and bridge copies — but before CMD:

```python
# 1. Create runner user
lines.append("RUN useradd -m -u 1000 runner")

# 2. Transfer whole workspace to runner (so they own non-locked files)
lines.append("RUN chown -R runner:runner /workspace")

# 3. Re-lock specific files (overrides above for locked items)
lines.extend(_locked_permission_lines(file_structure))

# 4. Lock /bridge so runner cannot read or execute scripts
if bridge_phases:
    lines.append("RUN chown -R root:root /bridge && chmod 700 /bridge")

# 5. Switch to runner
lines.append("USER runner")
```

**Permission model:**
- Unlocked workspace files: `runner`-owned, 644 (read/write)
- Locked workspace files: `root`-owned, 444 (read-only for runner)
- Locked directories: `root`-owned, 555 (traversable but not writable)
- `/bridge/`: `root`-owned, 700 (completely hidden from runner)

---

## Part 2: Instructor exec context (Racketeer)

### `racketeer/db/db.py` — new query

```python
async def get_user_is_teacher(pool: asyncpg.Pool, user_id: str) -> bool:
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT is_teacher FROM users WHERE id = $1", user_id)
    return bool(row and row["is_teacher"])
```

### `racketeer/adapters/websocket_adapter.py` — connect handler

```python
is_teacher = payload.get("is_teacher", False)
if not is_teacher and db_pool:
    is_teacher = await get_user_is_teacher(db_pool, user_id)
self.socket_users[sid] = {
    "user_id": user_id,
    "display_name": display_name,
    "color": color,
    "is_teacher": is_teacher,
}
```

All event handlers that call file service or terminal service determine `exec_user`:
```python
is_teacher = self.socket_users.get(sid, {}).get("is_teacher", False)
exec_user = "root" if is_teacher else "runner"
```

### `racketeer/services/file_service.py`

Add `exec_user: str = "runner"` parameter to all public methods (`read_file`, `write_file`, `create_item`, `move_item`, `delete_item`, `duplicate_item`). Pass `user=exec_user` to every `self.container_service.exec_command()` call.

### `racketeer/services/terminal_service.py`

Add `user: str = "runner"` param to `create_terminal()`. Pass to `exec_interactive()`. The `exec_interactive` method in `container_service.py` needs a `user` param added to `exec_create()` call.

---

## Part 3.5: Instructor group project access (Foundry)

Instructors should be able to join any student group's project container even though Canvas doesn't
list them as a group member. The fix is a targeted bypass in `foundry/routes/projects.py`.

### `foundry/routes/projects.py` — extend `_require_user`

```python
def _require_user(request: web.Request) -> tuple[str, str, bool]:
    """Decode JWT, return (user_id, bearer_token, is_teacher). Raises HTTPUnauthorized on failure."""
    ...
    is_teacher = bool(payload.get("is_teacher", False))
    return user_id, token, is_teacher
```

### `get_or_create_project` — bypass doorman for instructors

```python
user_id, token, is_teacher = _require_user(request)
...
if group_canvas_id is not None:
    project = await get_project_for_group(pool, group_canvas_id, course_id, assignment_id)
    if project is None:
        if not is_teacher:
            group_denied = await _verify_group_membership_with_doorman(
                config, token, course_id, assignment_id, group_canvas_id
            )
            if group_denied is not None:
                return web.json_response(group_denied, status=403)
```

Update `get_project_environment` to discard the new 3-tuple: `_require_user(request)`.

**Verification:** Call the endpoint with an instructor JWT (`is_teacher: true`) for a group the
instructor is not in. Should return 200/201. Repeat with a student JWT for a foreign group with no
existing project — should return 403.

---

## Part 3: Run/test socket events + Foundry environment endpoint

### New `runScript` socket event in `websocket_adapter.py`

Only one phase: `test`. The test script is responsible for building and running the code.

```python
@self.sio.event
async def runScript(sid, data):
    user = self.socket_users.get(sid, {})
    if not user.get("is_teacher"):
        return {"success": False, "error": "Not authorized"}
    project_name = self.socket_projects.get(sid)
    terminal_id = f"__bridge_test_{int(time.time())}"
    result = await self.terminal_service.create_terminal(
        project_name, terminal_id, rows=24, cols=80, user="root",
        command=["sh", "-c", 'exec "$BRIDGE_TEST_ENTRYPOINT"'],
    )
    if result:
        return {"success": True, "terminalId": terminal_id}
    return {"success": False, "error": "Failed to start test script"}
```

Output streams via existing `terminalOutput` events. Frontend opens a Shell tab with that ID.

### Foundry: `GET /api/projects/{slug}/environment`

New query in `foundry/db/db.py`:
```python
async def get_environment_by_project_slug(pool, slug: str) -> dict | None:
    async with pool.acquire() as conn:
        row = await conn.fetchrow("""
            SELECT e.id, e.name, e.language, e.scripts, e.file_structure
            FROM environments e JOIN projects p ON p.environment_id = e.id
            WHERE p.slug = $1
        """, slug)
    return dict(row) if row else None
```

New handler in `foundry/routes/projects.py`:
```python
async def get_project_environment(request: web.Request) -> web.Response:
    _require_user(request)  # auth required
    slug = request.match_info["slug"]
    env = await get_environment_by_project_slug(request.app["db"], slug)
    if not env:
        raise web.HTTPNotFound()
    return web.json_response(env)
```

Route: `GET /api/projects/{slug}/environment`

---

## Part 4: Real default environments

### `db/init.sql`

Remove the entire `DO $$ IF NOT EXISTS ... INSERT INTO environments ... $$` block. Dev users (`00000000-0000-0000-0000-000000000001` and `00000000-0000-0000-0000-000000000002`) remain.

### `scripts/seed_environments.py`

Python script (~150 lines) that:
1. Polls `http://foundry:3335/api/environments` until Foundry responds
2. Gets dev instructor JWT via `POST http://doorman:3334/auth/dev-login` with `{"user_id": "00000000-0000-0000-0000-000000000001"}`
3. Checks if environments already exist; skips if count > 0
4. Creates each environment via `POST http://foundry:3335/api/environments` as `multipart/form-data`
5. Polls each environment's status until `build_status == "ready"` or `"failed"`

**Python 3.11:**
- `workspace/main.py`: hello world with `main()` function
- `workspace/README.md` (locked: true): assignment instructions template
- `bridge/test/test.sh`: builds nothing (Python), runs `python3 main.py` then checks output or runs pytest
- `file_structure`: `[{name: "main.py", type: "file", locked: false}, {name: "README.md", type: "file", locked: true}]`
- `scripts`: `{entrypoint: "test.sh"}` (flat)

**C/C++11** (language: `c`, version: `C11`):
- `workspace/main.c`: hello world
- `workspace/Makefile`: `CC=gcc`, `CFLAGS=-std=c11 -Wall`, targets `all`/`clean`
- `bridge/test/test.sh`: compiles (`gcc -std=c11 -Wall -o main main.c`) then runs `./main` and checks output
- `scripts`: `{entrypoint: "test.sh"}` (flat)

**Node.js 22:**
- `workspace/index.js`: `console.log("Hello, World!");`
- `workspace/package.json`: minimal package.json
- `bridge/test/test.sh`: runs `node index.js` and checks output
- `scripts`: `{entrypoint: "test.sh"}` (flat)

### `docker-compose.yml` — seeder service

```yaml
seeder:
  profiles: ["seed"]
  build:
    context: ./scripts
    dockerfile: Dockerfile.seed
  depends_on:
    foundry:
      condition: service_healthy
    doorman:
      condition: service_healthy
  environment:
    - FOUNDRY_URL=http://foundry:3335
    - DOORMAN_URL=http://doorman:3334
  restart: "no"
```

Run once with: `docker compose --profile seed up seeder`

---

## Part 5: Frontend changes

### `frontend/src/lib/auth.ts` — JWT decode utility

```typescript
export function decodeJwtPayload(token: string): Record<string, unknown> | null {
    try {
        return JSON.parse(atob(token.split(".")[1]));
    } catch {
        return null;
    }
}
```

Use this to read `is_teacher` from the stored access token — no extra network call.

### `frontend/src/lib/foundry.ts` — new API call

```typescript
export async function getProjectEnvironment(slug: string): Promise<{
    scripts: Scripts;         // { entrypoint: string } | null
    file_structure: FileEntry[];
} | null>
```

Calls `GET /api/projects/{slug}/environment` with Bearer token.

### `frontend/src/components/codespace/projectContext.tsx`

```typescript
type ProjectContextType = {
    projectName: string;
    socket?: Socket;
    isInstructor: boolean;
    hasTestScript: boolean;   // true if environment has a test entrypoint
    lockedPaths: Set<string>;
};
```

`lockedPaths` is a flat `Set<string>` of locked file paths (e.g. `"README.md"`, `"tests/grader.py"`). Built from `file_structure` by recursively collecting paths of locked items and all descendants of locked directories.

### `frontend/src/app/(ide)/codespace/page.tsx`

Two additions:
1. `const isInstructor = useMemo(() => { const p = decodeJwtPayload(getAccessToken()); return !!p?.is_teacher; }, []);`
2. New `useEffect` on `projectName`: calls `getProjectEnvironment(projectName)` → sets `hasTestScript` (checks `!!env.scripts?.entrypoint`) and `lockedPaths` state → passed into `<ProjectProvider>`.

### `frontend/src/components/codespace/navbar/navbar.tsx`

Accept `isInstructor: boolean` and `hasTestScript: boolean` as props. Add button:

```tsx
{isInstructor && scripts?.test && (
    <Button size="sm" variant="ghost" onClick={handleRunTest}>
        <FlaskConical className="size-4 mr-1" /> Test
    </Button>
)}
```

`handleRunTest`: emits `runScript({})` via socket → on success, dispatches `addTabWithHeuristic` for a Shell tab with the returned `terminalId`.

### `frontend/src/components/codespace/directorytree/types.ts`

Add `locked?: boolean` to `ProjectStructureItem` type.

### `frontend/src/components/codespace/directorytree/fileElement.tsx`

- Read `lockedPaths` from `ProjectContext`
- Check `lockedPaths.has(filePath)` or any parent in set
- If locked: show `<Lock className="size-3" />` next to icon; add `disabled` + `pointer-events-none opacity-40` to Rename/Duplicate/Delete menu items

### `frontend/src/components/codespace/directorytree/directoryElement.tsx`

Same lock icon check using `lockedPaths`.

---

## Implementation order

1. `foundry/services/image_builder.py` — runner user + locked permissions (core security, affects all future builds)
2. `racketeer/` — `is_teacher` extraction + exec_user threading + `runScript` event
3. `foundry/` — new project environment endpoint
4. `db/init.sql` + `scripts/seed_environments.py` — real environments
5. Frontend: `auth.ts` + `foundry.ts` + `projectContext.tsx` + `page.tsx`
6. Frontend: Navbar Run/Test buttons
7. Frontend: File explorer lock UI

---

## Verification

- Build a new environment; inspect the generated Dockerfile: confirm `useradd runner`, `chown -R runner:runner /workspace`, `chmod 444` for locked files, `chmod 700 /bridge`, `USER runner`
- Shell into a student project container (`docker exec -u runner <container> bash`): confirm locked files are read-only and `/bridge` is inaccessible (`ls /bridge` fails)
- Shell in as root (`docker exec -u root <container> bash`): confirm full access
- Run `docker compose --profile seed up seeder`; verify 3 environments in DB with `build_status: "ready"`
- Open codespace as instructor: Run/Test buttons appear in navbar; clicking one opens a Shell tab with script output
- Open codespace as student: buttons do NOT appear
- Check locked files in file explorer: lock icon visible, Rename/Duplicate/Delete menu items are disabled

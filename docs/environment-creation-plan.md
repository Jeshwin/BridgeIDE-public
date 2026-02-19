# Foundry: Drop Templates, Build Docker Images, Add Languages

## Context

Three issues with the current `environments` implementation:

1. **Templates are redundant.** The `templates` table (and its scaffolding tables `projects`, `project_activity`, `project_collaborators`) was original boilerplate. The `environments` table already captures everything instructors need. Templates should be removed from the schema entirely.

2. **No Docker image is built.** `POST /api/environments` currently only writes to PostgreSQL. After an environment is created, Foundry needs to generate a Dockerfile from the spec and build a tagged Docker image (`bridgeide-env-{id}:latest`) in the background so student containers can be launched from it later.

3. **Language support gap.** The frontend LANGUAGES array includes Rust (not in scope). Supported set should be: **Python, Node.js, C, C++, Java, R**.

---

## Architecture

```
POST /api/environments
  → validate + INSERT into environments (build_status = 'pending')
  → return 201 immediately
  → asyncio.create_task(image_builder.build_environment_image(...))
       → UPDATE build_status = 'building'
       → generate Dockerfile string (language/version/packages/file_structure/scripts)
       → loop.run_in_executor(None, docker.images.build, ...)
       → UPDATE build_status = 'ready', docker_image = 'bridgeide-env-{id}:latest'
       → on error: UPDATE build_status = 'failed'
```

---

## Files to Modify

| File | Change |
|---|---|
| `foundry/db/init.sql` | Drop `templates` table + its inserts + trigger; remove `template_id` FK from `projects`; add `docker_image`, `build_status` columns to `environments` |
| `foundry/db/db.py` | Add `docker_image`, `build_status` to INSERT/SELECT; add `update_environment_build_status()` |
| `foundry/config.py` | Add `foundry_docker_socket` and `foundry_environments_path` fields |
| `foundry/main.py` | Import + wire `ImageBuilder` lifecycle (`init_image_builder`, `close_image_builder`) |
| `foundry/routes/environments.py` | Change to multipart parse; write script files to disk; fire `asyncio.create_task` for build |
| `frontend/src/components/dashboard/createenvironment.tsx` | Replace `rust` entry with `r` in `LANGUAGES`; swap `RustIcon` for `RIcon`; update scripts UI to folder picker + entrypoint input |
| `frontend/src/components/icons/languages/icons.tsx` | Add `RIcon` SVG export |
| `frontend/src/lib/foundry.ts` | Add `ScriptEntry`, `ScriptFiles` types; update `Scripts`; change `createEnvironment` to multipart FormData; add `docker_image`/`build_status` to `Environment` |
| `docker-compose.yml` | Add `environments-data` named volume mounted at `/app/environments` in the `foundry` service |

## Files to Create

| File | Purpose |
|---|---|
| `foundry/services/image_builder.py` | `ImageBuilder` class: Dockerfile generation + async Docker SDK image build |

---

## Scripts Data Model + File Upload (breaking change)

Scripts change from a plain string to a structured object AND include real file uploads. The instructor uploads a folder from their computer for each script phase (build/run/test). Those files are stored by Foundry and baked into the Docker image at `/bridge/{run,build,test}/` — inaccessible to students in `/workspace`.

**`scripts` JSONB shape** (stored in DB — metadata only, no file contents):
```json
{
  "build": { "entrypoint": "build.sh" },
  "run":   { "entrypoint": "main.py" },
  "test":  { "entrypoint": "run.sh" }
}
```
`entrypoint` is a path relative to the uploaded folder root (e.g., `"run.sh"` or `"subdir/run.sh"`). The actual files live on disk at `/app/environments/{env_id}/bridge/{phase}/`.

**Security model:** Foundry `COPY`s each script folder into `/bridge/{phase}/` in the Dockerfile. Students only get `/workspace` mounted; `/bridge/` is baked into the image layer and unreachable from the shell unless explicitly exec'd by the IDE.

**API change:** `POST /api/environments` becomes `multipart/form-data`. Parts:
- `spec` (application/json): all environment fields (name, language, language_version, packages, file_structure, scripts metadata)
- `run_files` (multiple files): all files from the instructor's run folder (optional)
- `build_files` (multiple files): all files from the build folder (optional)
- `test_files` (multiple files): all files from the test folder (optional)

Each file in the folder parts is uploaded with its **relative path** preserved in the filename (e.g., `tests/helpers/util.py` → filename `helpers/util.py` in the `test_files` part).

---

## Step-by-Step Implementation

### 1. `foundry/db/init.sql`

**Remove:**
- Entire `templates` table DDL block (lines 7–22)
- `DROP TRIGGER IF EXISTS update_templates_updated_at ON templates` + its `CREATE TRIGGER` block (lines 83–87)
- `INSERT INTO templates ... ON CONFLICT DO NOTHING` block (lines 121–129)
- `template_id UUID REFERENCES templates(id)` line from `projects` table DDL

**Add to `environments` table** (after `assignment_id INTEGER`, before `created_at`):
```sql
docker_image VARCHAR(255),
build_status VARCHAR(20) DEFAULT 'pending' NOT NULL,
```

**Add index:**
```sql
CREATE INDEX IF NOT EXISTS idx_environments_build_status ON environments(build_status);
```

**Add placeholder sample environments** — one per language + Python+NumPy. Use fixed UUID `00000000-0000-0000-0000-000000000001` as `owner_id`. Scripts are `{}` (no uploaded files for seed data):

```sql
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM environments LIMIT 1) THEN
    INSERT INTO environments (name, owner_id, language, language_version, packages, file_structure, scripts)
    VALUES
      ('Python Starter',
       '00000000-0000-0000-0000-000000000001', 'python', '3.11',
       '[]',
       '[{"name":"main.py","type":"file","locked":false}]',
       '{}'),

      ('Python + NumPy',
       '00000000-0000-0000-0000-000000000001', 'python', '3.11',
       '[{"name":"numpy","version":"latest"}]',
       '[{"name":"main.py","type":"file","locked":false}]',
       '{}'),

      ('Node.js Starter',
       '00000000-0000-0000-0000-000000000001', 'nodejs', '20',
       '[]',
       '[{"name":"index.js","type":"file","locked":false}]',
       '{}'),

      ('C Starter',
       '00000000-0000-0000-0000-000000000001', 'c', 'C17',
       '[]',
       '[{"name":"main.c","type":"file","locked":false}]',
       '{}'),

      ('C++ Starter',
       '00000000-0000-0000-0000-000000000001', 'cpp', 'C++17',
       '[]',
       '[{"name":"main.cpp","type":"file","locked":false}]',
       '{}'),

      ('Java Starter',
       '00000000-0000-0000-0000-000000000001', 'java', '21',
       '[]',
       '[{"name":"Main.java","type":"file","locked":false}]',
       '{}'),

      ('R Starter',
       '00000000-0000-0000-0000-000000000001', 'r', '4.3',
       '[]',
       '[{"name":"main.R","type":"file","locked":false}]',
       '{}');
  END IF;
END $$;
```

> **Dev note:** `init.sql` only runs on a fresh volume. Reset with `docker compose down -v && docker compose up`.

---

### 2. `foundry/db/db.py`

**`create_environment`** — add `docker_image, build_status` to RETURNING clause (no change to INSERT — those columns have defaults).

**`list_environments`** — add `docker_image, build_status` to SELECT column list.

**New function:**
```python
async def update_environment_build_status(
    pool: asyncpg.Pool,
    environment_id: str,
    build_status: str,
    docker_image: str | None = None,
) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE environments
            SET build_status = $1,
                docker_image = COALESCE($2, docker_image),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $3
            """,
            build_status,
            docker_image,
            environment_id,
        )
```
`COALESCE($2, docker_image)` preserves the existing value when `docker_image=None` is passed.

**`_row_to_dict`** — add `"docker_image": row["docker_image"]` and `"build_status": row["build_status"]`.

---

### 3. `foundry/services/image_builder.py` (new file)

**Base image lookup table:**
```python
_BASE_IMAGES = {
    "python":  {"3.12": "python:3.12-slim", "3.11": "python:3.11-slim", "3.10": "python:3.10-slim", "3.9": "python:3.9-slim"},
    "nodejs":  {"22": "node:22-slim", "20": "node:20-slim", "18": "node:18-slim"},
    "c":       {"C17": "gcc:14-bookworm", "C11": "gcc:14-bookworm", "C99": "gcc:14-bookworm"},
    "cpp":     {"C++23": "gcc:14-bookworm", "C++20": "gcc:14-bookworm", "C++17": "gcc:14-bookworm"},
    "java":    {"21": "eclipse-temurin:21-jdk-alpine", "17": "eclipse-temurin:17-jdk-alpine", "11": "eclipse-temurin:11-jdk-alpine"},
    "r":       {"4.4": "r-base:4.4", "4.3": "r-base:4.3", "4.2": "r-base:4.2"},
}
```

**Package install lines per language:**
- `python` → `RUN pip install --no-cache-dir pkg==ver ...` (omit `==ver` if version is `"latest"`)
- `nodejs` → `RUN npm install -g pkg@ver ...`
- `c`/`cpp` → `RUN apt-get update && apt-get install -y --no-install-recommends {pkgs} && rm -rf /var/lib/apt/lists/*`
- `java` → skip (Maven deps require pom.xml; log a warning)
- `r` → `RUN Rscript -e "install.packages(c('pkg1','pkg2'), repos='https://cloud.r-project.org')"`

**Dockerfile generation** (scripts are `{"entrypoint": "..."}` objects or absent):
```dockerfile
FROM {base_image}
WORKDIR /workspace
RUN {package installs}
RUN mkdir -p {workspace folder entries from file_structure}
# For each phase that has uploaded files on disk:
COPY bridge/run/  /bridge/run/
COPY bridge/build/ /bridge/build/
COPY bridge/test/ /bridge/test/
RUN chmod +x /bridge/run/{entrypoint} /bridge/build/{entrypoint} /bridge/test/{entrypoint}
ENV BRIDGE_RUN_ENTRYPOINT="/bridge/run/{scripts['run']['entrypoint']}"
ENV BRIDGE_BUILD_ENTRYPOINT="/bridge/build/{scripts['build']['entrypoint']}"
ENV BRIDGE_TEST_ENTRYPOINT="/bridge/test/{scripts['test']['entrypoint']}"
CMD ["bash"]
```

**Tar context:** The Docker build context must include the Dockerfile **plus** the script files:
```
Dockerfile
bridge/
  run/   ← files from /app/environments/{env_id}/bridge/run/
  build/ ← files from /app/environments/{env_id}/bridge/build/
  test/  ← files from /app/environments/{env_id}/bridge/test/
```
Use `tarfile` to pack in-memory (`io.BytesIO`) — walk the on-disk bridge dirs for the env and add each file to the tar with the `bridge/phase/relative_path` key.

**`ImageBuilder` class:**
- `__init__(docker_socket, environments_base_path)` — creates `docker.DockerClient`, pings it
- `_build_tar_context(dockerfile_content, env_id)` → `io.BytesIO` — packs Dockerfile + bridge files
- `_sync_build(tar_context, image_tag)` — blocking; calls `images.build(fileobj=tar, custom_context=True, tag=image_tag, rm=True, pull=True, decode=True)`; iterates log generator; raises on `"error"` key
- `async build_environment_image(pool, environment_id, language, language_version, packages, file_structure, scripts)`:
  1. `await update_environment_build_status(pool, env_id, "building")`
  2. Generate Dockerfile string
  3. Build tar context (includes bridge files from disk)
  4. `await loop.run_in_executor(None, self._sync_build, tar_context, tag)`
  5. On success: `await update_environment_build_status(pool, env_id, "ready", docker_image=tag)`
  6. On `ValueError`/`BuildError`/`Exception`: `await update_environment_build_status(pool, env_id, "failed")`
- `close()` — `self.client.close()`

---

### 4. `foundry/config.py`

Add two fields:
```python
foundry_docker_socket: str = "unix:///var/run/docker.sock"
foundry_environments_path: str = "/app/environments"
```
docker-compose already passes `FOUNDRY_DOCKER_SOCKET`. `FOUNDRY_ENVIRONMENTS_PATH` defaults to `/app/environments` — mount as a named volume so environments survive container restarts.

---

### 5. `foundry/main.py`

Add two lifecycle coroutines and wire them:
```python
async def init_image_builder(app):
    try:
        app["image_builder"] = ImageBuilder(
            app["config"].foundry_docker_socket,
            app["config"].foundry_environments_path,
        )
    except Exception as exc:
        logger.warning("ImageBuilder unavailable (Docker not connected): %s", exc)
        app["image_builder"] = None

async def close_image_builder(app):
    if app.get("image_builder"):
        app["image_builder"].close()
```

In `create_app()`:
```python
app.on_startup.append(init_db)
app.on_startup.append(init_image_builder)
app.on_cleanup.append(close_image_builder)
app.on_cleanup.append(close_db)
```

---

### 6. `foundry/routes/environments.py`

**`post_environment` becomes multipart.** Full flow:

```python
async def post_environment(request: web.Request) -> web.Response:
    user_id = _require_user(request)

    # 1. Parse multipart
    reader = await request.multipart()
    spec = None
    phase_files: dict[str, list[tuple[str, bytes]]] = {"run": [], "build": [], "test": []}

    async for part in reader:
        if part.name == "spec":
            spec = json.loads(await part.read())
        elif part.name in ("run_files", "build_files", "test_files"):
            phase = part.name.replace("_files", "")
            data = await part.read()
            phase_files[phase].append((part.filename, data))  # filename = relative path within folder

    if spec is None:
        raise web.HTTPBadRequest(text="Missing 'spec' part")

    # 2. Validate required fields
    name = (spec.get("name") or "").strip()
    language = (spec.get("language") or "").strip()
    language_version = (spec.get("language_version") or "").strip()
    if not name: raise web.HTTPBadRequest(text="'name' is required")
    if not language: raise web.HTTPBadRequest(text="'language' is required")
    if not language_version: raise web.HTTPBadRequest(text="'language_version' is required")

    data = { "name": name, "language": language, "language_version": language_version,
             "packages": spec.get("packages", []), "file_structure": spec.get("file_structure", []),
             "scripts": spec.get("scripts", {}), "course_id": spec.get("course_id"),
             "assignment_id": spec.get("assignment_id") }

    # 3. Insert environment row
    pool = request.app["db"]
    env = await create_environment(pool, user_id, data)
    env_id = env["id"]

    # 4. Write script files to disk: /app/environments/{env_id}/bridge/{phase}/{relative_path}
    base = Path(request.app["config"].foundry_environments_path) / env_id / "bridge"
    for phase, files in phase_files.items():
        if files:
            for rel_path, content in files:
                dest = base / phase / rel_path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(content)

    # 5. Trigger async image build
    image_builder = request.app.get("image_builder")
    if image_builder is not None:
        asyncio.create_task(image_builder.build_environment_image(
            pool=pool, environment_id=env_id,
            language=env["language"], language_version=env["language_version"],
            packages=env["packages"], file_structure=env["file_structure"],
            scripts=env["scripts"],
        ))

    return web.json_response(env, status=201)
```
Add `import asyncio`, `import json`, `from pathlib import Path` at top.

---

### 7. `frontend/src/components/icons/languages/icons.tsx`

Add `RIcon` export at the end of the file (after `SwiftIcon`):
```tsx
export function RIcon({ className, ...props }: React.HTMLAttributes<HTMLOrSVGElement>) {
    return (
        <svg viewBox="0 0 128 128" xmlns="http://www.w3.org/2000/svg"
             className={cn("size-4", className)} {...props}>
            <circle cx="64" cy="64" r="60" fill="#2369BD" />
            <text x="64" y="88" textAnchor="middle" fontSize="72" fontWeight="bold"
                  fontFamily="serif" fill="white">R</text>
        </svg>
    );
}
```

---

### 8. `frontend/src/components/dashboard/createenvironment.tsx`

**Import line:** replace `RustIcon` with `RIcon`.

**`LANGUAGES` array:** replace the `rust` entry:
```typescript
{
    value: "r",
    label: "R",
    Icon: RIcon,
    versions: ["4.4", "4.3", "4.2"],
},
```

**`FormState` — scripts type change:**
```typescript
type ScriptFormEntry = {
    files: File[];        // from folder picker
    entrypoint: string;   // relative path within the folder
};

// In FormState:
scripts: {
    build: ScriptFormEntry | null;
    run:   ScriptFormEntry | null;
    test:  ScriptFormEntry | null;
};
```
`INITIAL_STATE.scripts` = `{ build: null, run: null, test: null }`.

**Scripts UI:** Each of the three script rows has:
1. A hidden `<input type="file" webkitdirectory multiple ref={...} />` triggered by a "Choose Folder" button
2. A display label showing the selected folder name + file count (e.g., `"tests/ (4 files)"`)
3. A text `<Input>` for the entrypoint path (placeholder: `"run.sh"`)

```tsx
const runFolderRef = useRef<HTMLInputElement>(null);
// ... similar for build, test

function handleFolderSelect(key: keyof typeof form.scripts, e: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    setForm(prev => ({
        ...prev,
        scripts: { ...prev.scripts, [key]: files.length ? { files, entrypoint: prev.scripts[key]?.entrypoint ?? "" } : null }
    }));
}

// Render (for each phase):
<div className="flex flex-col gap-1">
  <span className="text-sm text-muted-foreground">{label}:</span>
  <div className="flex gap-2 items-center">
    <input type="file" ref={ref} webkitdirectory="" multiple className="hidden"
           onChange={e => handleFolderSelect(key, e)} />
    <Button type="button" variant="outline" size="sm" onClick={() => ref.current?.click()}>
      Choose Folder
    </Button>
    <span className="text-xs text-muted-foreground">
      {form.scripts[key]?.files.length
        ? `${form.scripts[key]!.files[0].webkitRelativePath.split("/")[0]}/ (${form.scripts[key]!.files.length} files)`
        : "No folder selected"}
    </span>
  </div>
  <Input placeholder="run.sh" value={form.scripts[key]?.entrypoint ?? ""}
         onChange={e => setForm(prev => ({ ...prev, scripts: { ...prev.scripts,
           [key]: { files: prev.scripts[key]?.files ?? [], entrypoint: e.target.value } } }))}
         className="text-sm" />
</div>
```

**Submit — construct FormData:**
```typescript
const scriptFiles = {
    run:   form.scripts.run?.files ?? null,
    build: form.scripts.build?.files ?? null,
    test:  form.scripts.test?.files ?? null,
};
const scriptsMeta: Scripts = {};
if (form.scripts.run?.entrypoint)   scriptsMeta.run   = { entrypoint: form.scripts.run.entrypoint };
if (form.scripts.build?.entrypoint) scriptsMeta.build = { entrypoint: form.scripts.build.entrypoint };
if (form.scripts.test?.entrypoint)  scriptsMeta.test  = { entrypoint: form.scripts.test.entrypoint };

await createEnvironment({ ...payload, scripts: scriptsMeta }, scriptFiles);
```

---

### 9. `frontend/src/lib/foundry.ts`

**Replace `Scripts` type and add `ScriptEntry` and `ScriptFiles`:**
```typescript
export type ScriptEntry = {
  entrypoint: string;   // relative path within the uploaded folder
};

export type Scripts = {
  build?: ScriptEntry | null;
  run?: ScriptEntry | null;
  test?: ScriptEntry | null;
};

export type ScriptFiles = {
  run?: File[] | null;
  build?: File[] | null;
  test?: File[] | null;
};
```

**Update `createEnvironment` to send multipart:**
```typescript
export async function createEnvironment(
  payload: CreateEnvironmentPayload,
  scriptFiles: ScriptFiles = {},
): Promise<Environment> {
  const token = getAccessToken();
  if (!token) throw new Error("Not authenticated");

  const fd = new FormData();
  fd.append("spec", JSON.stringify(payload));

  for (const file of scriptFiles.run   ?? []) fd.append("run_files",   file, file.webkitRelativePath.split("/").slice(1).join("/"));
  for (const file of scriptFiles.build ?? []) fd.append("build_files", file, file.webkitRelativePath.split("/").slice(1).join("/"));
  for (const file of scriptFiles.test  ?? []) fd.append("test_files",  file, file.webkitRelativePath.split("/").slice(1).join("/"));

  const r = await fetch(`${API.foundry}/api/environments`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },  // NO Content-Type — browser sets multipart boundary
    body: fd,
  });
  if (!r.ok) throw new Error(r.status === 401 ? "Sign in again" : "Failed to create environment");
  return r.json();
}
```

**Update `Environment` type:**
```typescript
export type Environment = {
  id: string;
  name: string;
  owner_id: string;
  language: string;
  language_version: string;
  packages: PackageEntry[];
  file_structure: FileEntry[];
  scripts: Scripts;
  course_id: number | null;
  assignment_id: number | null;
  docker_image: string | null;   // set after build completes
  build_status: string;          // 'pending' | 'building' | 'ready' | 'failed'
  created_at: string;
  updated_at: string;
};
```

---

## Verification

1. Reset DB: `docker compose down -v && docker compose up --build`
2. `curl http://localhost:3335/health` → `{"status":"ok"}`
3. Login as teacher dev user → open a course page → "Create Environment" button visible
4. Create an environment (e.g., Python 3.11 + numpy) → dialog closes immediately (201)
5. Check build status in DB:
   ```bash
   docker exec bridgeide-projects-db-1 psql -U foundry -d projects \
     -c "SELECT name, build_status, docker_image FROM environments;"
   ```
   Should transition: `pending` → `building` → `ready`
6. Verify Docker image exists:
   ```bash
   docker images | grep bridgeide-env
   ```
7. Try R language in dialog — verify versions 4.4/4.3/4.2 appear and folder picker works for scripts
8. `GET /api/foundry/api/environments` — response includes `docker_image` and `build_status` fields

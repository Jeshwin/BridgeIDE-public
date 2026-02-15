# LSP Plan — Full Language Server Protocol Integration

**Status:** Proposed
**Relates to:** [architecture-plan.md](./architecture-plan.md)

---

## Problem

The editor currently loads syntax highlighting via `@codemirror/language-data` (dynamic language detection already implemented), but has no intelligence layer. There are no diagnostics, hover info, completions beyond basic word matching, or go-to-definition for any language.

Per-language linting binaries (ESLint, pyflakes, etc.) would only solve diagnostics for a subset of languages and can't provide hover, completions, or cross-file analysis. A Language Server Protocol integration covers all of this uniformly across every language.

---

## Goals

1. **Diagnostics** — real-time errors and warnings for all languages
2. **Hover info** — type information and documentation on any identifier
3. **Language-aware completions** — completions from the language server (beyond basic word matching already provided by `autocompletion()`)
4. **Go-to-definition** — jump to the declaration of any symbol
5. **All languages** — driven by the language server configured for each project

---

## Architecture

```
Client (CodeMirror)               Racketeer Backend                 Container (Docker)
  │                                     │                                 │
  │  lspRequest(method, params, id) ──► │                                 │
  │                                     │  JSON-RPC over stdio  ────────► │  language server
  │                                     │                       ◄──────── │  (e.g. tsserver)
  │  lspResponse(id, result/error)  ◄── │                                 │
  │                                     │                                 │
  │  lspDiagnostics(filePath, diags)◄── │ (publishDiagnostics push)       │
```

- `LspService` spawns **one language server process per project** inside its Docker container using `container_service.exec_interactive`
- The language server binary is chosen from a new `language` field in each project's config entry
- JSON-RPC messages are exchanged over the process's stdio (standard LSP transport)
- `LspService` maps outgoing requests to pending callbacks by `id`, resolves them when the response arrives
- File open/change notifications (`textDocument/didOpen`, `textDocument/didChange`) are sent automatically by the backend when `openFile` and `pushUpdates` socket events fire — no client round-trip needed
- Diagnostics arrive as `textDocument/publishDiagnostics` notifications from the language server; `LspService` converts them to `Diagnostic[]` (CodeMirror format) and emits `lspDiagnostics` to the correct socket

---

## New Socket Events

| Direction | Event | Payload |
|---|---|---|
| Client → Server | `lspRequest` | `{ filePath: string, method: string, params: any, id: number }` |
| Server → Client | `lspResponse` | `{ id: number, result?: any, error?: { code: number, message: string } }` |
| Server → Client | `lspDiagnostics` | `{ filePath: string, diagnostics: Diagnostic[] }` |

`Diagnostic` shape (matches `@codemirror/lint`):
```typescript
{ from: number, to: number, severity: "error" | "warning" | "info" | "hint", message: string, source?: string }
```

---

## New Backend Files

### `racketeer/services/lsp_service.py`

New `LspService` class:
- `start(project_name)` — spawns language server in container, starts stdio reader task
- `stop(project_name)` — sends `shutdown` + `exit` to language server, terminates process
- `send_request(project_name, method, params, id)` — writes JSON-RPC request to stdin, stores pending callback
- `send_notification(project_name, method, params)` — writes JSON-RPC notification to stdin (no id, no response expected)
- `_read_loop(project_name)` — async task: reads `Content-Length`-framed messages from stdout, dispatches responses to pending callbacks and pushes `publishDiagnostics` to socket
- `register_diagnostics_callback(project_name, callback)` — called by `WebSocketAdapter` to wire diagnostics → socket emit

### `racketeer/adapters/websocket_adapter.py` (updates)

- Add `lsp_service: LspService` parameter to `__init__`
- On `openFile`: call `lsp_service.send_notification(project, "textDocument/didOpen", {...})`
- On `pushUpdates` (accepted): call `lsp_service.send_notification(project, "textDocument/didChange", {...})`
- Add `lspRequest` event handler: forward to `lsp_service.send_request(...)`, emit `lspResponse` when resolved

### `racketeer/main.py` (updates)

- Instantiate `LspService(container_service, project_registry)`
- Pass to `WebSocketAdapter`

---

## New Frontend Files

### `frontend/src/components/codespace/codemirror/socketLinter.ts`

CodeMirror `@codemirror/lint` extension that:
- Listens for `lspDiagnostics` socket events for the current `filePath`
- Converts the server's `Diagnostic[]` into a `StateEffect` dispatched to the editor view
- Uses `linter()` configured with a passive source (diagnostics are pushed, not polled)

### `frontend/src/components/codespace/codemirror/socketCompletion.ts`

CodeMirror completion source that:
- On trigger, emits `lspRequest` with `textDocument/completion` + cursor position
- Awaits `lspResponse` and converts `CompletionItem[]` to CodeMirror `Completion[]`

### `frontend/src/components/codespace/codemirror/socketHover.ts`

CodeMirror hover tooltip source that:
- On hover, emits `lspRequest` with `textDocument/hover` + position
- Awaits `lspResponse` and displays the `contents` as a tooltip

---

## Dockerfile Changes

Each project's Dockerfile is updated based on its configured language:

| Language | Binary to install |
|---|---|
| TypeScript / JavaScript | `npm install -g typescript-language-server typescript` |
| Python | `pip install python-lsp-server` |
| Rust | `rustup component add rust-analyzer` |
| C / C++ | `apt-get install -y clangd` |

---

## Project Config Change

Add a `language` field to each entry in `racketeer/config/projects.json`:

```json
{
  "name": "example-project",
  "container_name": "example-project",
  "working_dir": "/workspace",
  "image": "example-project:latest",
  "language": "typescript"
}
```

`LspService` reads this field at startup to choose the language server binary.

---

## Verification

1. Open a `.ts` file with a type error → red underlines appear within ~1s; hover gutter icon to see message
2. Hover over a TypeScript identifier → a tooltip shows the type signature and JSDoc comment
3. Type a partial method name → language server completions appear in the popup (including methods not yet in the document)
4. Go-to-definition keybinding → cursor jumps to the declaration of the symbol under cursor

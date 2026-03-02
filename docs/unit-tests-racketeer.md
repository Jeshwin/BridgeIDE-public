The BridgeIDE Racketeer service was tested using the \texttt{pytest} framework for Python. The tests target the real-time collaboration engine and file-path normalisation logic---the pure-function core of the Racketeer service. These specific tests were chosen because they exercise the CodeMirror operational-transform algorithm that keeps every collaborator's editor state consistent, and the document versioning system that prevents lost edits. Docker-dependent services (file I/O, terminals, containers) and WebSocket event handlers are documented as pseudo-code test specifications for future integration testing.

\subsubsection*{Test 1: CodeMirror ChangeSet — Retain Only}

This test verifies the simplest ChangeSet operation: retaining all characters without modification. The retain operation is the foundation of every ChangeSet; if it miscounts characters, all subsequent inserts and deletes will be applied at the wrong position, corrupting the document.

\begin{verbatim}
def test_retain_only(self):
    """[5] on 'hello' retains all characters — returns 'hello'."""
    assert apply_changes("hello", [5]) == "hello"
\end{verbatim}

\subsubsection*{Test 2: CodeMirror ChangeSet — Simple Insert}

This test confirms that text can be inserted at the end of a document. Insert operations are the most common editing action, and their correctness directly determines whether every keystroke a student types appears in the right place for all collaborators.

\begin{verbatim}
def test_simple_insert(self):
    """[5, [0, ' world']] on 'hello' inserts ' world' at end."""
    result = apply_changes("hello", [5, [0, " world"]])
    assert result == "hello world"
\end{verbatim}

\subsubsection*{Test 3: CodeMirror ChangeSet — Replace}

This test validates the combined delete-and-insert operation, which is how find-and-replace and auto-complete features work in the editor. A bug here would cause replacement text to appear at the wrong offset or leave stale characters behind.

\begin{verbatim}
def test_replace(self):
    """[2, [3, 'XY'], 2] on 'abcdefg' -> 'abXYfg'."""
    result = apply_changes("abcdefg", [2, [3, "XY"], 2])
    assert result == "abXYfg"
\end{verbatim}

\subsubsection*{Test 4: CollabManager — Document Creation}

This test ensures that the collaboration manager correctly initialises a new document entry with version zero and the provided content. Document creation is the entry point for all collaborative editing; if the initial state is wrong, every subsequent update will produce incorrect results.

\begin{verbatim}
def test_get_or_create_doc_new(self):
    """Creates entry with version 0 and initial content."""
    cm = CollabManager()
    entry = cm.get_or_create_doc("proj-a", "main.py", "print('hi')")
    assert entry["version"] == 0
    assert entry["doc"] == "print('hi')"
    assert entry["history"] == []
\end{verbatim}

\subsubsection*{Test 5: CollabManager — Push Updates Accepted}

This test verifies the core collaboration workflow: a client sends edits at the current version, the server applies them, and the version number increments. This is the happy path for real-time collaboration---every character a student types flows through this code path.

\begin{verbatim}
def test_push_updates_accepted(self):
    """Applies changes, bumps version, extends history."""
    cm = CollabManager()
    cm.get_or_create_doc("proj-a", "main.py", "hello")
    result = cm.push_updates("proj-a", "main.py", 0, [
        {"changes": [5, [0, " world"]]}
    ])
    assert result["accepted"] is True
    assert result["version"] == 1
    assert cm.get_doc("proj-a", "main.py") == "hello world"
\end{verbatim}

\subsubsection*{Test 6: CollabManager — Stale Version Rejected}

This test confirms that when a client sends edits based on an outdated version, the server rejects them and returns the missed updates so the client can rebase. This conflict-resolution mechanism prevents two students' edits from overwriting each other.

\begin{verbatim}
def test_push_updates_rejected_stale_version(self):
    """Client behind -> returns missed updates."""
    cm = CollabManager()
    cm.get_or_create_doc("proj-a", "main.py", "hello")
    cm.push_updates("proj-a", "main.py", 0, [
        {"changes": [5, [0, "!"]]}
    ])
    result = cm.push_updates("proj-a", "main.py", 0, [
        {"changes": [5, [0, "?"]]}
    ])
    assert result["accepted"] is False
    assert len(result["updates"]) == 1
\end{verbatim}

\subsubsection*{Test 7: File Path Normalisation}

This test ensures that file paths with leading slashes are correctly normalised before being used in container exec commands. Without normalisation, a path like \texttt{/src/main.py} would resolve to the container's root filesystem instead of the project workspace, causing file-not-found errors or unintended writes to system directories.

\begin{verbatim}
def test_strips_leading_slash(self):
    """/src/main.py -> src/main.py."""
    assert FileService._normalize_path(None, "/src/main.py") == "src/main.py"
\end{verbatim}

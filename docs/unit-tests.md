BridgeIDE was tested using the \texttt{pytest} framework for Python across all three backend services---Doorman (authentication), Foundry (environment management), and Racketeer (real-time collaboration)---totalling 63 unit tests. The tests target pure-function business logic: authentication token handling, Docker image generation, and the collaborative editing algorithm. Below are five of the most critical tests.

\subsubsection*{Test 1: JWT Token Round-Trip Verification}

This test verifies that a JWT token created for a given user decodes back to the original identity. JWT tokens are the primary authentication mechanism for all BridgeIDE API requests, so their correctness is essential to system security.

\begin{verbatim}
def test_create_and_decode_token_round_trip(self):
    token = create_token(user_id=self._uid, email=self._email)
    payload = decode_token(token)
    assert payload is not None
    assert payload["sub"] == str(self._uid)
    assert payload["email"] == self._email
\end{verbatim}

\subsubsection*{Test 2: Refresh Token Encryption Round-Trip}

This test ensures Canvas OAuth refresh tokens can be encrypted for secure database storage and later decrypted to their original form. Confidentiality of refresh tokens at rest is a critical security requirement.

\begin{verbatim}
def test_encrypt_decrypt_round_trip(self):
    original = "canvas-refresh-token-abc123"
    ciphertext = encrypt_refresh_token(original)
    assert ciphertext != original
    assert decrypt_refresh_token(ciphertext) == original
\end{verbatim}

\subsubsection*{Test 3: Canvas Enrollment Role Determination}

This test verifies that BridgeIDE correctly maps Canvas enrollment data to application roles (Teacher, TA, Student). Role determination drives access control throughout the application.

\begin{verbatim}
def test_role_teacher(self):
    enrollments = [{"user_id": 42, "type": "TeacherEnrollment"}]
    assert _role_from_enrollments(enrollments, canvas_id=42) == "Teacher"
\end{verbatim}

\subsubsection*{Test 4: Dockerfile Generation for Python Environments}

This test validates the complete Dockerfile generation pipeline for a minimal Python environment, ensuring the correct base image, working directory, and shell entrypoint are produced. This is the foundational test for the container image-build pipeline.

\begin{verbatim}
def test_basic_python_dockerfile(self):
    df = _generate_dockerfile(
        language="python", language_version="3.12",
        packages=[], file_structure=[], scripts={},
        bridge_phases=[], has_workspace_files=False,
    )
    assert "FROM python:3.12-slim" in df
    assert "WORKDIR /workspace" in df
    assert 'CMD ["bash"]' in df
\end{verbatim}

\subsubsection*{Test 5: Real-Time Collaborative Edit Push}

This test verifies the core collaboration workflow: a client sends edits at the current document version, the server applies them, and the version increments. Every keystroke a student types in a shared session flows through this code path.

\begin{verbatim}
def test_push_updates_accepted(self):
    cm = CollabManager()
    cm.get_or_create_doc("proj-a", "main.py", "hello")
    result = cm.push_updates("proj-a", "main.py", 0, [
        {"changes": [5, [0, " world"]]}
    ])
    assert result["accepted"] is True
    assert result["version"] == 1
    assert cm.get_doc("proj-a", "main.py") == "hello world"
\end{verbatim}

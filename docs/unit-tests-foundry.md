The BridgeIDE Foundry service was tested using the \texttt{pytest} framework for Python. The tests target the pure-function business logic that underpins environment image generation, Dockerfile construction, and HTTP authentication---the core responsibilities of the Foundry service. These specific tests were chosen because they exercise the deterministic, side-effect-free functions that translate instructor environment specifications into Docker build artifacts. Route handlers and Docker-dependent code are documented as pseudo-code test specifications for future integration testing once the API surface stabilises.

\subsubsection*{Test 1: Python Package Install Lines}

This test verifies that the Dockerfile package-installation line generator produces the correct \texttt{pip install} syntax for Python packages with pinned versions. Correct package installation is critical because a wrong version specifier could silently install an incompatible library in every student container.

\begin{verbatim}
def test_python_packages_with_versions(self):
    """Python packages produce 'pip install name==ver'."""
    pkgs = [
        {"name": "flask", "version": "3.0.0"},
        {"name": "requests", "version": "2.31.0"},
    ]
    lines = _package_install_lines("python", pkgs)
    assert len(lines) == 1
    assert "pip install --no-cache-dir" in lines[0]
    assert "flask==3.0.0" in lines[0]
    assert "requests==2.31.0" in lines[0]
\end{verbatim}

\subsubsection*{Test 2: Node.js Package Install Lines}

This test ensures that Node.js packages are installed globally using the correct \texttt{npm install -g name@version} syntax. Global installation is necessary because student containers run scripts via bridge entrypoints that expect packages to be available system-wide.

\begin{verbatim}
def test_nodejs_packages(self):
    """Node.js packages produce 'npm install -g name@ver'."""
    pkgs = [{"name": "express", "version": "4.18.2"}]
    lines = _package_install_lines("nodejs", pkgs)
    assert len(lines) == 1
    assert "npm install -g" in lines[0]
    assert "express@4.18.2" in lines[0]
\end{verbatim}

\subsubsection*{Test 3: Directory Creation from File Structure}

This test confirms that workspace directory metadata from the instructor's environment specification is correctly converted into \texttt{mkdir -p} commands. These directories define the initial project layout that students see when they first open their workspace.

\begin{verbatim}
def test_mkdir_lines_with_folders(self):
    """Folders produce 'RUN mkdir -p /workspace/...'."""
    fs = [
        {"name": "src", "type": "folder"},
        {"name": "tests", "type": "folder"},
    ]
    lines = _mkdir_lines(fs)
    assert len(lines) == 1
    assert "mkdir -p" in lines[0]
    assert "/workspace/src" in lines[0]
    assert "/workspace/tests" in lines[0]
\end{verbatim}

\subsubsection*{Test 4: Basic Dockerfile Generation}

This test validates the complete Dockerfile generation pipeline for a minimal Python environment. It ensures the correct base image is selected, the working directory is set, and the container launches with a bash shell. This is the foundational test for the entire image-build pipeline.

\begin{verbatim}
def test_basic_python_dockerfile(self):
    """Generates correct FROM, WORKDIR, CMD for Python."""
    df = _generate_dockerfile(
        language="python",
        language_version="3.12",
        packages=[], file_structure=[], scripts={},
        bridge_phases=[], has_workspace_files=False,
    )
    assert "FROM python:3.12-slim" in df
    assert "WORKDIR /workspace" in df
    assert 'CMD ["bash"]' in df
\end{verbatim}

\subsubsection*{Test 5: Unsupported Language Raises Error}

This test ensures that requesting an unsupported language/version combination raises a clear \texttt{ValueError} rather than producing an invalid Dockerfile. Early failure prevents wasted build time and confusing Docker error messages.

\begin{verbatim}
def test_unsupported_language_raises(self):
    """Invalid language/version raises ValueError."""
    with pytest.raises(ValueError, match="Unsupported language/version"):
        _generate_dockerfile(
            language="cobol", language_version="99",
            packages=[], file_structure=[], scripts={},
            bridge_phases=[], has_workspace_files=False,
        )
\end{verbatim}

\subsubsection*{Test 6: Bridge Script Entrypoint Configuration}

This test verifies that when an instructor provides run/test scripts, the generated Dockerfile includes the correct \texttt{COPY}, \texttt{chmod}, and \texttt{ENV} directives. These entrypoints are how BridgeIDE executes student code in a controlled manner, so their correct configuration is essential for the IDE's run and test functionality.

\begin{verbatim}
def test_dockerfile_with_bridge_scripts(self):
    """Includes COPY and chmod for run/build/test phases."""
    df = _generate_dockerfile(
        language="nodejs", language_version="22",
        packages=[], file_structure=[],
        scripts={
            "run": {"entrypoint": "run.sh"},
            "test": {"entrypoint": "test.sh"},
        },
        bridge_phases=["run", "test"],
        has_workspace_files=False,
    )
    assert "COPY bridge/run/ /bridge/run/" in df
    assert "COPY bridge/test/ /bridge/test/" in df
    assert "chmod +x" in df
\end{verbatim}

\subsubsection*{Test 7: Bearer Token Extraction}

This test confirms that the bearer token extraction utility correctly parses the \texttt{Authorization: Bearer <token>} header used by all Foundry API endpoints. This function is the gateway for JWT authentication---if it fails to extract the token, every authenticated endpoint becomes inaccessible.

\begin{verbatim}
def test_bearer_token_valid(self):
    """Extracts token from 'Bearer xxx' header."""
    req = FakeRequest({"Authorization": "Bearer my-jwt-token"})
    assert _bearer_token(req) == "my-jwt-token"

def test_bearer_token_missing(self):
    """Returns None when no Authorization header."""
    req = FakeRequest({})
    assert _bearer_token(req) is None
\end{verbatim}

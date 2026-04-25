"""Seed default environments into BridgeIDE via the Foundry API.

Run once after the stack is up:
    docker compose --profile seed up seeder

Skips seeding entirely if any environments already exist (idempotent).
"""

import json
import os
import sys
import time

import jwt
import requests

FOUNDRY_URL = os.environ.get("FOUNDRY_URL", "http://foundry:3335")
DOORMAN_SECRET_KEY = os.environ.get("DOORMAN_SECRET_KEY", "")

# Dev instructor created in db/init.sql
DEV_INSTRUCTOR_ID = "00000000-0000-0000-0000-000000000001"
DEV_INSTRUCTOR_EMAIL = "dev.instructor@bridgeide.local"

# ---------------------------------------------------------------------------
# Environment definitions
# ---------------------------------------------------------------------------

ENVIRONMENTS = [
    {
        "spec": {
            "name": "Python 3.11",
            "language": "python",
            "language_version": "3.11",
            "packages": [],
            "file_structure": [
                {"name": "main.py", "type": "file", "locked": False},
                {"name": "README.md", "type": "file", "locked": True},
            ],
            "scripts": {"entrypoint": "test.sh"},
        },
        "workspace_files": {
            "main.py": b'def main():\n    print("Hello, World!")\n\nif __name__ == "__main__":\n    main()\n',
            "README.md": b"# Assignment\n\nComplete the `main()` function in `main.py`.\n",
        },
        "test_files": {
            "test.sh": (
                b"#!/bin/bash\n"
                b"set -e\n"
                b'echo "=== Running tests ==="\n'
                b"output=$(python3 main.py)\n"
                b'if echo "$output" | grep -q "Hello"; then\n'
                b'    echo "PASS: Output contains Hello"\n'
                b"else\n"
                b'    echo "FAIL: Expected Hello in output, got: $output"\n'
                b"    exit 1\n"
                b"fi\n"
            ),
        },
    },
    {
        "spec": {
            "name": "C / C11",
            "language": "c",
            "language_version": "C11",
            "packages": [],
            "file_structure": [
                {"name": "main.c", "type": "file", "locked": False},
                {"name": "Makefile", "type": "file", "locked": False},
            ],
            "scripts": {"entrypoint": "test.sh"},
        },
        "workspace_files": {
            "main.c": b'#include <stdio.h>\n\nint main(void) {\n    printf("Hello, World!\\n");\n    return 0;\n}\n',
            "Makefile": b"CC = gcc\nCFLAGS = -std=c11 -Wall -Wextra\n\nall: main\n\nmain: main.c\n\t$(CC) $(CFLAGS) -o main main.c\n\nclean:\n\trm -f main\n",
        },
        "test_files": {
            "test.sh": (
                b"#!/bin/bash\n"
                b"set -e\n"
                b'echo "=== Compiling ==="\n'
                b"gcc -std=c11 -Wall -o main main.c\n"
                b'echo "=== Running ==="\n'
                b"output=$(./main)\n"
                b'if echo "$output" | grep -q "Hello"; then\n'
                b'    echo "PASS"\n'
                b"else\n"
                b'    echo "FAIL: got: $output"\n'
                b"    exit 1\n"
                b"fi\n"
            ),
        },
    },
    {
        "spec": {
            "name": "Node.js 22",
            "language": "nodejs",
            "language_version": "22",
            "packages": [],
            "file_structure": [
                {"name": "index.js", "type": "file", "locked": False},
                {"name": "package.json", "type": "file", "locked": False},
            ],
            "scripts": {"entrypoint": "test.sh"},
        },
        "workspace_files": {
            "index.js": b'console.log("Hello, World!");\n',
            "package.json": b'{\n  "name": "workspace",\n  "version": "1.0.0",\n  "main": "index.js"\n}\n',
        },
        "test_files": {
            "test.sh": (
                b"#!/bin/bash\n"
                b"set -e\n"
                b'echo "=== Running ==="\n'
                b"output=$(node index.js)\n"
                b'if echo "$output" | grep -q "Hello"; then\n'
                b'    echo "PASS"\n'
                b"else\n"
                b'    echo "FAIL: got: $output"\n'
                b"    exit 1\n"
                b"fi\n"
            ),
        },
    },
]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def wait_for_foundry(timeout: int = 120) -> None:
    print(f"Waiting for Foundry at {FOUNDRY_URL} …", flush=True)
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.get(f"{FOUNDRY_URL}/health", timeout=5)
            if r.status_code == 200:
                print("Foundry is up.", flush=True)
                return
        except requests.RequestException:
            pass
        time.sleep(3)
    print("ERROR: Foundry did not become ready in time.", file=sys.stderr)
    sys.exit(1)


def get_dev_token() -> str:
    """Generate a JWT for the dev instructor using the shared secret key."""
    if not DOORMAN_SECRET_KEY:
        print("ERROR: DOORMAN_SECRET_KEY is not set", file=sys.stderr)
        sys.exit(1)
    now = int(time.time())
    payload = {
        "sub": DEV_INSTRUCTOR_ID,
        "email": DEV_INSTRUCTOR_EMAIL,
        "is_teacher": True,
        "iat": now,
        "exp": now + 24 * 3600,
    }
    return jwt.encode(payload, DOORMAN_SECRET_KEY, algorithm="HS256")


def already_seeded(token: str) -> bool:
    r = requests.get(
        f"{FOUNDRY_URL}/api/environments",
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    r.raise_for_status()
    envs = r.json()
    return len(envs) > 0


def create_env(token: str, env_def: dict) -> str:
    """POST multipart form to create environment; returns env id."""
    files = []

    files.append(
        ("spec", (None, json.dumps(env_def["spec"]), "application/json"))
    )

    for name, content in env_def.get("workspace_files", {}).items():
        files.append(("workspace_files", (name, content, "application/octet-stream")))

    for name, content in env_def.get("test_files", {}).items():
        files.append(("test_files", (name, content, "application/octet-stream")))

    r = requests.post(
        f"{FOUNDRY_URL}/api/environments",
        headers={"Authorization": f"Bearer {token}"},
        files=files,
        timeout=30,
    )
    r.raise_for_status()
    env = r.json()
    print(f"  Created environment: {env['name']} ({env['id']})", flush=True)
    return env["id"]


def wait_for_build(token: str, env_id: str, timeout: int = 300) -> bool:
    """Poll until build_status is 'ready' or 'failed'. Returns True on success."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = requests.get(
            f"{FOUNDRY_URL}/api/environments/{env_id}",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
        r.raise_for_status()
        status = r.json().get("build_status")
        if status == "ready":
            return True
        if status == "failed":
            return False
        print(f"  [{env_id[:8]}] build_status={status} …", flush=True)
        time.sleep(10)
    return False


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    wait_for_foundry()

    token = get_dev_token()
    print("Got dev instructor token.", flush=True)

    if already_seeded(token):
        print("Environments already exist — skipping seed.", flush=True)
        return

    print(f"Seeding {len(ENVIRONMENTS)} environments …", flush=True)
    for env_def in ENVIRONMENTS:
        env_id = create_env(token, env_def)
        print(f"  Waiting for image build: {env_def['spec']['name']} …", flush=True)
        ok = wait_for_build(token, env_id)
        if ok:
            print(f"  ✓ {env_def['spec']['name']} ready", flush=True)
        else:
            print(f"  ✗ {env_def['spec']['name']} build failed", file=sys.stderr)

    print("Seeding complete.", flush=True)


if __name__ == "__main__":
    main()

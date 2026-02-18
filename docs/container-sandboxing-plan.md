# Container Sandboxing Plan

**Status:** Proposed
**Relates to:** [architecture-plan.md](./architecture-plan.md) — Requirement 2 (Dynamic Containers) & Requirement 3 (AWS Hosting)

---

## Problem

All containers currently share a single Docker bridge network (`bridgeide-network`). This means:
- A project container can reach doorman (auth), foundry, racketeer, and both databases directly by hostname
- Project containers can reach each other (multi-tenant data leakage risk)
- No structural barrier prevents malicious code in a project container from probing or attacking the infrastructure

## Goals

1. **Network isolation** — project containers cannot reach infra services (doorman, foundry, racketeer, databases)
2. **Multi-tenant isolation** — project containers cannot reach each other
3. **Docker socket protection** — project containers never have Docker socket access
4. **Outbound internet preserved** — projects still need `npm install`, `pip install`, `git clone`, etc.
5. **Scalable** — works for arbitrary numbers of dynamically-created containers, not just the two current examples

---

## Core Architectural Insight: Docker exec ≠ Network

`docker exec` (and the Python Docker SDK's `exec_run`, `exec_create`, `exec_start`) communicates with the Docker daemon via the **Unix socket**, not the bridge network. Racketeer does **not** need to be on the same Docker network as project containers to exec into them.

This makes the isolation clean: project containers can be placed on a dedicated `sandbox-network` (or isolated per-container networks) with no infra services as members, and racketeer continues to exec into them via its mounted `/var/run/docker.sock`.

---

## Solution: Separate Sandbox Network + Per-Project Isolation

### Local Dev (Docker Compose)

**Target topology:**

```
infra-network (bridge)          sandbox-network (bridge)
  ├── users-db                    ├── example-project
  ├── projects-db                 └── theroost-project
  ├── doorman
  ├── foundry                   Racketeer execs into sandbox containers
  ├── racketeer ─────────────── via /var/run/docker.sock (NOT the network)
  └── frontend
```

**Key properties of sandbox-network:**
- Standard bridge (no `internal: true`) — containers retain outbound internet access
- No infra services are members — project containers cannot resolve `doorman`, `racketeer`, `foundry`, `users-db`, or `projects-db` hostnames
- Docker's embedded DNS only resolves names for containers on the **same** network, so project containers cannot discover each other if on different networks (see dynamic scaling section below)

### Scaling to Dynamic Container Creation

The two-network model (`infra-network` / `sandbox-network`) handles isolation from infra but does **not** isolate project containers from each other if they share `sandbox-network`. For multi-tenant isolation at scale, **Foundry's ContainerManager creates a dedicated per-project Docker network at provisioning time**.

```
infra-network                      Per-project networks (created dynamically by Foundry)
  ├── infra services...               project-abc123-net  →  project-abc123 (sole member)
  └── racketeer (exec via socket)     project-def456-net  →  project-def456 (sole member)
                                      project-ghi789-net  →  project-ghi789 (sole member)
```

Each project container is the **sole member** of its own network. Containers on different networks cannot communicate. Racketeer reaches all of them via the Docker socket regardless.

---

## Changes Required

### 1. `docker-compose.yml` — Network Topology

Replace the single `bridgeide-network` with two networks. This is the only change needed for the existing static example containers.

**Networks section:**
```yaml
networks:
  infra-network:
    driver: bridge

  sandbox-network:
    driver: bridge
    # No 'internal: true' — projects need outbound internet access
```

**All infra services** — change `networks: [bridgeide-network]` → `networks: [infra-network]`:
- users-db, projects-db, doorman, foundry, racketeer, frontend

**Project containers** — move to sandbox-network:
```yaml
example-project:
  networks:
    - sandbox-network

theroost-project:
  networks:
    - sandbox-network
```

Racketeer's `volumes: [/var/run/docker.sock:/var/run/docker.sock]` and all inter-service env vars (e.g. `RACKETEER_DOORMAN_URL=http://doorman:3334`) are unchanged — they rely on `infra-network` and the Docker socket.

> **Note on current example containers:** The two static containers (`example-project`, `theroost-project`) will share `sandbox-network` and can therefore reach each other. Once dynamic container creation is implemented (see below), each project gets its own network and this limitation goes away. For now this is an acceptable trade-off.

---

### 2. `foundry/services/container_manager.py` — Per-Project Network Creation

When Foundry creates a new project container, it also creates a dedicated Docker network and connects the container exclusively to it. The existing architecture plan (`architecture-plan.md`, Section 2.1) shows the planned `ContainerManager` using `client.containers.create()` with `network="bridgeide-network"`. This needs to change.

**Updated `create_project_container` logic (additions shown):**

```python
async def create_project_container(
    self, project_id: str, template_image: str, project_files_path: str
) -> Optional[str]:
    container_name = f"project-{project_id[:8]}"
    network_name = f"project-{project_id[:8]}-net"

    # 1. Create isolated per-project network
    network = self.client.networks.create(
        name=network_name,
        driver="bridge",
        labels={
            "bridgeide.project_id": project_id,
            "bridgeide.managed": "true",
        }
        # No 'internal': projects need outbound internet (npm, pip, git)
    )

    # 2. Create container with NO network assignment
    container = self.client.containers.create(
        image=template_image,
        name=container_name,
        detach=True,
        tty=True,
        stdin_open=True,
        working_dir="/workspace",
        volumes={
            project_files_path: {'bind': '/workspace', 'mode': 'rw'}
        },
        mem_limit="512m",
        cpu_quota=50000,
        network_mode="none",   # Start with no network
        labels={
            "bridgeide.project_id": project_id,
            "bridgeide.managed": "true",
        }
    )

    # 3. Connect container to its dedicated network
    network.connect(container)

    # 4. Store network_name in projects-db for later teardown
    return container.id
```

**Network teardown on project deletion:**
```python
async def delete_project_container(self, project_id: str, container_id: str):
    container = self.client.containers.get(container_id)
    container.stop()
    container.remove()

    network_name = f"project-{project_id[:8]}-net"
    try:
        network = self.client.networks.get(network_name)
        network.remove()
    except docker.errors.NotFound:
        pass
```

Store `network_name` in the `projects` table (already has `metadata JSONB` column for this).

---

### 3. Security Hardening (Optional but Recommended)

Add to project container service definitions in `docker-compose.yml` and in Foundry's `create_project_container`:

```yaml
# docker-compose.yml (static example containers)
example-project:
  security_opt:
    - no-new-privileges:true
  cap_drop:
    - ALL
```

```python
# foundry/services/container_manager.py (dynamic containers)
container = self.client.containers.create(
    ...
    security_opt=["no-new-privileges:true"],
    cap_drop=["ALL"],
)
```

Project container Dockerfiles should also run as a non-root user:
```dockerfile
RUN useradd -m -u 1000 devuser
USER devuser
```

Docker socket is already **not** mounted in project containers — this remains true.

---

## Production: AWS (Hybrid ECS, per architecture-plan.md)

The existing [architecture-plan.md](./architecture-plan.md) already recommends a Hybrid ECS approach: Fargate for stateless services (doorman, racketeer, frontend) and EC2 for Foundry (needs Docker socket). The sandboxing model maps directly to this:

```
VPC
  Infra subnet  ← Fargate tasks: doorman, racketeer, frontend
                ← EC2 instance: foundry (Docker socket access)
                ← RDS: users-db, projects-db

  (no "sandbox subnet" needed — project containers live on the same EC2 host as Foundry,
   but on isolated Docker bridge networks, same as local dev)
```

**On the Foundry EC2 host:**
- Each project container gets its own Docker bridge network (same pattern as local dev)
- Infra services on Fargate are in a **separate VPC subnet** and protected by **security groups** that block inbound from the EC2 host's project container IPs
- The EC2 instance's Docker bridge networks are host-local — project containers cannot route to Fargate task IPs in the infra subnet

**Security groups:**
- `sg-infra` (Fargate tasks + RDS): no inbound from `sg-foundry-ec2` except on specific ports needed by racketeer/foundry
- Project container bridge networks on the EC2 host are NAT'd through the host's interface — security group on the EC2 instance controls what outbound traffic project containers can reach

**ECS Exec (if Racketeer moves to Fargate in future):**

If racketeer is eventually moved to Fargate (no Docker socket), the exec mechanism would need to change to ECS Exec (SSM-based). This is a future consideration — for now racketeer on Fargate still talks to the EC2-hosted Foundry, which can proxy exec requests. This is out of scope for the current sandboxing work.

---

## Implementation Order

1. **`docker-compose.yml` network split** — zero code changes, immediate isolation gain
   - Test: `docker exec -it example-project curl http://doorman:3334/health` should fail (name not resolved)
   - Test: File ops and terminal in frontend still work (racketeer execs via socket, unaffected)

2. **Foundry `ContainerManager` with per-project networks** — implement alongside Phase 2 (Dynamic Containers) from `architecture-plan.md`
   - Per-project network creation is a ~10-line addition to the planned `create_project_container` method
   - Requires storing `network_name` in `projects` table metadata for teardown

3. **Security hardening** — add `no-new-privileges`, `cap_drop: ALL` to project containers; update project Dockerfiles to use non-root users

4. **AWS deployment** — follow hybrid ECS approach in `architecture-plan.md`; security groups enforce infra isolation at the VPC level as a second layer of defense

---

## Verification

| Test | Expected Result |
|------|----------------|
| `docker exec -it example-project curl http://doorman:3334` | Connection refused / name not resolved |
| `docker exec -it example-project curl http://theroost-project` | Name not resolved (once per-project networks are in use) |
| `docker exec -it example-project curl https://registry.npmjs.org` | Succeeds (outbound internet preserved) |
| Frontend file read/write | Works (racketeer exec via socket unaffected) |
| Frontend terminal | Works (PTY via socket unaffected) |
| New project created via Foundry | Container has its own network, cannot reach other projects |
| Project deleted via Foundry | Container network cleaned up, no orphaned networks |

---

## Files to Modify

| File | Change |
|------|--------|
| `docker-compose.yml` | Replace `bridgeide-network` with `infra-network` + `sandbox-network`; move services accordingly |
| `foundry/services/container_manager.py` *(new, per architecture-plan.md)* | Add per-project network creation/teardown to `create_project_container` and `delete_project_container` |
| `foundry/db/init.sql` | Store `network_name` in `projects.metadata` JSONB (no schema change needed — `metadata` column already exists) |
| `projects/Example/Dockerfile` | Add non-root user |
| `projects/TheRoost/Dockerfile` | Add non-root user |

**No changes required to:** `racketeer/services/container_service.py`, `terminal_service.py`, `file_service.py`, `websocket_adapter.py` — exec goes via the Docker socket, not the network.

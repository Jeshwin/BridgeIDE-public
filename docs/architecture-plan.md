# BridgeIDE Architecture & Implementation Plan

**Living Document for Team Reference**
*Last Updated: February 2026*

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Current Architecture](#current-architecture)
3. [Requirement 1: Racketeer Database Authorization](#requirement-1-racketeer-database-authorization)
4. [Requirement 2: Dynamic Project Container Creation](#requirement-2-dynamic-project-container-creation)
5. [Requirement 3: AWS Hosting Strategy](#requirement-3-aws-hosting-strategy)
6. [Implementation Roadmap](#implementation-roadmap)
7. [Security Considerations](#security-considerations)

---

## Executive Summary

BridgeIDE is a cloud IDE platform with four core services:
- **Doorman** (port 3334): Authentication & authorization
- **Foundry** (port 3335): Project management & container orchestration
- **Racketeer** (port 3333): WebSocket server for file/terminal operations
- **Frontend** (port 3000): Next.js web application

This document outlines three major enhancements:
1. Moving Racketeer from static JSON to database-backed authorization
2. Enabling dynamic Docker container creation through Foundry
3. Deploying the platform to AWS

---

## Current Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     BridgeIDE Platform                       │
│                                                              │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌────────┐ │
│  │ Frontend │───►│ Racketeer│───►│ Foundry  │───►│Doorman │ │
│  │ :3000    │    │ :3333    │    │ :3335    │    │ :3334  │ │
│  │ (Next.js)│    │ (Socket) │    │ (Projects)│   │ (Auth) │ │
│  └──────────┘    └────┬─────┘    └─────┬────┘    └───┬────┘ │
│                       │                │             │       │
│              ┌────────┴────────────────┴─────────────┘       │
│              │                                               │
│              ▼                                               │
│  ┌─────────────────┐    ┌──────────────────────────────────┐ │
│  │ Docker Daemon   │    │  bridgeide (PostgreSQL)  :5432   │ │
│  │ (project        │    │  users, sessions, refresh_tokens │ │
│  │  containers)    │    │  environments, projects          │ │
│  └─────────────────┘    └──────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

### Key Issues to Address

| Issue | Current State | Target State |
|-------|--------------|--------------|
| Project Authorization | Static `projects.json` file | Database-backed with user permissions |
| Container Creation | Hardcoded in docker-compose.yml | Dynamic creation via Foundry API |
| Hosting | Local Docker Compose | AWS ECS with auto-scaling |

---

## Requirement 1: Racketeer Database Authorization

### Problem

Racketeer currently uses a static `projects.json` file and performs **no authentication or authorization**. Anyone with a project name can connect and perform any operation.

### Solution: API-Based Authorization via Foundry

```
Frontend ──► Racketeer (WebSocket) ──► Foundry API ──► projects-db
                                   ──► Doorman API ──► users-db (JWT validation)
```

### Implementation Steps

#### 1.1 Create AuthService in Racketeer

**New file:** `racketeer/services/auth_service.py`

```python
from enum import Enum
from dataclasses import dataclass

class Role(Enum):
    OWNER = "owner"
    EDITOR = "editor"
    VIEWER = "viewer"

@dataclass
class UserContext:
    user_id: str
    email: str
    username: str
    is_admin: bool = False

class AuthService:
    def __init__(self, doorman_url: str, foundry_url: str):
        self.doorman_url = doorman_url
        self.foundry_url = foundry_url

    async def validate_jwt(self, token: str) -> Optional[UserContext]:
        """Validate JWT token via Doorman API."""
        # POST to doorman/auth/verify

    async def check_project_permission(
        self, user_id: str, project_slug: str, required_role: Role
    ) -> bool:
        """Check user has permission for project via Foundry API."""

    async def get_project_info(self, project_slug: str) -> Optional[Dict]:
        """Get project info including container details."""
```

#### 1.2 Update WebSocket Connection Handler

**File:** `racketeer/adapters/websocket_adapter.py`

Modify the `connect` handler to:
1. Extract JWT from auth object or query params
2. Validate JWT via Doorman API
3. Check project permission via Foundry API
4. Store user context and role for the socket session

```python
@self.sio.event
async def connect(sid, environ, auth):
    # Extract and validate JWT
    token = auth.get('token') if auth else params.get("token")
    user_context = await self.auth_service.validate_jwt(token)
    if not user_context:
        await self.sio.emit("authError", "Invalid token", room=sid)
        return False

    # Check permission
    has_permission = await self.auth_service.check_project_permission(
        user_context.user_id, project_slug, Role.VIEWER
    )
    if not has_permission:
        await self.sio.emit("authError", "Access denied", room=sid)
        return False

    # Store context
    self.socket_users[sid] = user_context
    self.socket_roles[sid] = project_info.get('role')
```

#### 1.3 Add Role-Based Permission Checks

```python
def _require_editor_role(self, sid: str) -> bool:
    role = self.socket_roles.get(sid)
    return role in [Role.OWNER.value, Role.EDITOR.value]

# Apply to write operations:
# - updateFile, addItem, moveItem, renameItem, deleteItem, duplicateItem
# - terminalInput (terminal write requires editor role)
```

#### 1.4 Add Required API Endpoints

**Doorman** (`doorman/main.py`):
- `POST /auth/verify` - Validate JWT, return user info

**Foundry** (`foundry/main.py`):
- `GET /projects/{slug}` - Get project info
- `GET /projects/{slug}/permissions/{user_id}` - Check user permission

#### 1.5 Update Frontend

Update Socket.IO connection to include JWT:

```typescript
const newSocket = io(`http://localhost:3333`, {
    query: { project: projectName },
    auth: { token: getAuthToken() }
});

newSocket.on("authError", (message) => {
    router.push("/login");
});
```

### Permission Matrix

| Operation | Viewer | Editor | Owner |
|-----------|--------|--------|-------|
| getFileContents | Yes | Yes | Yes |
| getProjectStructure | Yes | Yes | Yes |
| updateFile | No | Yes | Yes |
| addItem | No | Yes | Yes |
| deleteItem | No | Yes | Yes |
| moveItem | No | Yes | Yes |
| terminalInput | No | Yes | Yes |
| Manage collaborators | No | No | Yes |

---

## Requirement 2: Dynamic Project Container Creation

### Problem

Project containers are currently hardcoded in `docker-compose.yml`. Users cannot create new projects.

### Solution: Foundry as Container Orchestrator

Foundry already has Docker socket access. We'll add a ContainerManager service to create/manage containers dynamically.

### Implementation Steps

#### 2.1 Create ContainerManager Service

**New file:** `foundry/services/container_manager.py`

```python
class ContainerManager:
    def __init__(self, docker_socket: str):
        self.client = docker.DockerClient(base_url=docker_socket)

    async def create_project_container(
        self, project_id: str, template_image: str, project_files_path: str
    ) -> Optional[str]:
        container_name = f"project-{project_id[:8]}"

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
            cpu_quota=50000,  # 50% of one CPU
            network="bridgeide-network",
            labels={
                "bridgeide.project_id": project_id,
                "bridgeide.managed": "true"
            }
        )
        return container.id

    async def start_container(self, container_id: str) -> bool: ...
    async def stop_container(self, container_id: str) -> bool: ...
    async def delete_container(self, container_id: str) -> bool: ...
```

#### 2.2 Project Creation Flow

```
1. User clicks "New Project" → Foundry API
2. Foundry validates user & template
3. Foundry creates project directory from template
4. Foundry creates Docker container
5. Foundry saves to projects-db
6. Foundry creates owner permission in users-db
7. Return project slug to frontend
8. Frontend redirects to /codespace?project={slug}
```

#### 2.3 Container Lifecycle Management

Add background task to stop idle containers:

```python
class ContainerLifecycleManager:
    idle_timeout = 3600  # 1 hour

    async def start_monitoring(self):
        while True:
            await self._check_idle_containers()
            await asyncio.sleep(300)  # Every 5 minutes

    async def _check_idle_containers(self):
        idle_projects = await get_idle_projects(self.idle_timeout)
        for project in idle_projects:
            if container_status == 'running':
                await stop_container(project.container_name)
                await update_project_status(project.id, 'stopped')
```

#### 2.4 Update Racketeer ProjectRegistry

Replace static JSON registry with dynamic API-based lookup:

```python
class DynamicProjectRegistry:
    def __init__(self, foundry_url: str):
        self.foundry_url = foundry_url
        self._cache: Dict[str, Project] = {}
        self._cache_ttl = 60  # seconds

    async def get_project(self, slug: str) -> Optional[Project]:
        # Check cache, fetch from Foundry if needed
```

### Security Considerations for Containers

| Concern | Mitigation |
|---------|------------|
| Resource exhaustion | Memory limit (512MB), CPU quota (50%) per container |
| Container escape | Use non-root user in containers, read-only root filesystem where possible |
| Network attacks | Project containers on isolated network, no external access |
| Malicious images | Only allow containers from approved template images |
| Docker socket access | Only Foundry has Docker socket; validate all inputs |

---

## Requirement 3: AWS Hosting Strategy

### The Core Constraint: Docker Socket

Both Foundry and Racketeer rely on `/var/run/docker.sock` in ways that cannot be trivially replaced:

- **Foundry** (`image_builder.py`, `container_manager.py`): calls `docker build`, `containers.create`, `networks.create`
- **Racketeer** (`container_service.py`, `terminal_service.py`): calls `exec_create` + `exec_start(socket=True)` to obtain a **raw persistent TCP socket** for PTY sessions, then reads it byte-by-byte in an asyncio loop

The PTY socket model is incompatible with Fargate (no Docker daemon) and with AWS ECS Execute Command (SSM protocol — completely different from Docker's exec stream, high per-operation latency, requires SSM agent in every container image). **Foundry and Racketeer must run on EC2** to keep the Docker socket.

### Recommended Architecture: Hybrid ECS

```
Internet
    │
    ▼
┌─────────────────────────────────────────────────────────────────┐
│  Application Load Balancer (HTTPS :443)                          │
│  /api/doorman/*   → Doorman  (Fargate)                           │
│  /api/foundry/*   → Foundry  (EC2)                               │
│  /socket.io/*     → Racketeer (EC2, sticky sessions)             │
│  /*               → Frontend (Fargate)                           │
└──────────────────────────┬──────────────────────────────────────┘
                           │ Private Subnets
             ┌─────────────┴──────────────┐
             │                            │
    ┌────────▼────────┐         ┌─────────▼──────────────────────┐
    │  Fargate Tasks  │         │  ECS on EC2 (c5.xlarge)        │
    │  ┌───────────┐  │         │                                 │
    │  │ Frontend  │  │         │  ┌─────────┐  ┌─────────────┐  │
    │  └───────────┘  │         │  │ Foundry │  │  Racketeer  │  │
    │  ┌───────────┐  │         │  │ECS task │  │  ECS task   │  │
    │  │ Doorman   │  │         │  └────┬────┘  └──────┬──────┘  │
    │  └───────────┘  │         │       └───────────────┘         │
    └────────┬────────┘         │       /var/run/docker.sock       │
             │                  │                │                 │
             │                  │  ┌─────────────▼─────────────┐  │
             │                  │  │     Project Containers     │  │
             │                  │  │   (bridgeide-env-* images) │  │
             │                  │  │   per-project bridge nets  │  │
             │                  │  │   /workspace ← EFS mount   │  │
             │                  │  └───────────────────────────┘  │
             │                  └─────────────────────────────────┘
             │
    ┌────────▼──────────────────────────────────────┐
    │                 Private Subnet                 │
    │  ┌──────────────────┐  ┌────────────────────┐  │
    │  │  RDS PostgreSQL  │  │        EFS         │  │
    │  │  db.t3.medium    │  │  /projects/{id}/   │  │
    │  │  Multi-AZ        │  │  → /workspace      │  │
    │  └──────────────────┘  └────────────────────┘  │
    └────────────────────────────────────────────────┘

AWS CodeBuild (isolated, on-demand):
  Triggered by Foundry → S3 build context → docker build → ECR push

Amazon ECR:
  bridgeide-envs     — environment images (bridgeide-env-{env_id})
  bridgeide-services — Foundry, Racketeer, Doorman, Frontend images
```

### Service Placement

| Service | Launch Type | Reason |
|---------|-------------|--------|
| Frontend | Fargate | Stateless |
| Doorman | Fargate | Stateless, no Docker needed |
| Foundry | ECS on EC2 | Needs Docker socket for `ContainerManager` |
| Racketeer | ECS on EC2 | Needs Docker socket for PTY exec sessions |
| Project containers | Docker-managed on EC2 | Started by Foundry/Racketeer via Docker SDK |

### Image Building: AWS CodeBuild

Foundry's `ImageBuilder._sync_build` currently calls `docker build` via the socket. On AWS this is replaced by:

1. Upload the tar build context (already assembled by `_build_tar_context`) to S3
2. Call `boto3.client('codebuild').start_build(...)` with the S3 source
3. Poll `codebuild.batch_get_builds()` for completion; update `build_status` in DB

The CodeBuild `buildspec.yml`:
```yaml
version: 0.2
phases:
  pre_build:
    commands:
      - aws ecr get-login-password | docker login --username AWS --password-stdin $ECR_REPO
  build:
    commands:
      - docker build -t $ECR_REPO:$IMAGE_TAG .
  post_build:
    commands:
      - docker push $ECR_REPO:$IMAGE_TAG
```

All Dockerfile generation logic in `ImageBuilder` is unchanged — only `_sync_build` is replaced.

### Project Container Lifecycle on EC2

`ContainerManager` runs on the EC2 host with the Docker socket mounted. The only change needed: swap local image tags (`bridgeide-env-{id}:latest`) for full ECR URIs and add ECR auth via `boto3` before `containers.create`. The Docker SDK calls themselves (`containers.create`, `networks.create`, `container.start`) are unchanged.

EFS is mounted on EC2 at `/mnt/efs`. Each project's workspace lives at `/mnt/efs/projects/{project_id}/` and is bind-mounted as `/workspace` inside the container.

### WebSocket / Socket.IO (Racketeer)

ALB natively supports WebSocket (HTTP/1.1 Upgrade). **Sticky sessions are required** on the Racketeer target group — Racketeer holds PTY socket state and in-memory terminal sessions per connection. If a reconnecting WebSocket lands on a different instance, those sessions are lost.

- ALB target group: stickiness type `lb_cookie`, duration 86400s
- ALB listener: `/socket.io/*` → Racketeer target group (sticky)

### Database Connection

The `DOORMAN_DATABASE_URL` / `FOUNDRY_DATABASE_URL` env vars are unchanged in shape. On AWS the `db` hostname becomes the RDS endpoint. Credentials are injected via ECS task definition `secrets` blocks from Secrets Manager — no code change.

### Networking

- **Public subnets**: ALB, NAT Gateway
- **Private subnets**: All ECS tasks, RDS, EFS
- Project containers NAT outbound internet through the NAT Gateway (for `pip install`, `npm install`)
- `sg-rds`: inbound 5432 from Fargate tasks (Doorman) and EC2 workers (Foundry) only
- `sg-efs`: inbound 2049 (NFS) from EC2 workers only

### Code Changes Required

Only 3 targeted changes across the entire codebase:

| File | Change |
|------|--------|
| `foundry/services/image_builder.py` | Replace `_sync_build` (Docker socket) with S3 upload + CodeBuild call. Everything else unchanged. |
| `foundry/services/container_manager.py` | Swap local image tags for ECR URIs; add ECR auth before `containers.create`. Docker SDK calls unchanged. |
| `racketeer/models/project.py` | Replace static `projects.json` registry with dynamic DB/Foundry API lookup. `Project` dataclass unchanged. |

### Cost Estimate (Monthly)

| Component | Service | Cost |
|-----------|---------|------|
| Application Load Balancer | ALB | ~$25 |
| Fargate (Frontend + Doorman) | Fargate | ~$40 |
| EC2 — 2x c5.xlarge (1yr Reserved) | EC2 | ~$85 |
| RDS PostgreSQL db.t3.medium Multi-AZ | RDS | ~$60 |
| EFS (50GB + provisioned throughput) | EFS | ~$25 |
| ECR (10GB) | ECR | ~$10 |
| CodeBuild (100 builds/month) | CodeBuild | ~$5 |
| S3 + Secrets Manager + Route 53 | Various | ~$10 |
| NAT Gateway | NAT | ~$35 |
| Data transfer | Various | ~$20 |
| **Total** | | **~$315/month** |

---

## Implementation Roadmap

### Phase 1: Authorization (Priority: High)

| Task | Files | Effort |
|------|-------|--------|
| Add Doorman `/auth/verify` endpoint | `doorman/main.py` | 1 day |
| Add Foundry project/permission endpoints | `foundry/main.py` | 2 days |
| Create Racketeer AuthService | `racketeer/services/auth_service.py` | 1 day |
| Update WebSocket connection handler | `racketeer/adapters/websocket_adapter.py` | 2 days |
| Add role-based permission checks | `racketeer/adapters/websocket_adapter.py` | 1 day |
| Update frontend Socket.IO connection | `frontend/src/app/(ide)/codespace/page.tsx` | 1 day |
| Remove hardcoded auth from middleware | `frontend/src/middleware.ts` | 0.5 days |

### Phase 2: Dynamic Containers (Priority: Medium)

| Task | Files | Effort |
|------|-------|--------|
| Create ContainerManager service | `foundry/services/container_manager.py` | 2 days |
| Add project creation API | `foundry/routes/projects.py` | 2 days |
| Add template management API | `foundry/routes/templates.py` | 1 day |
| Add container lifecycle management | `foundry/services/lifecycle.py` | 1 day |
| Replace static ProjectRegistry | `racketeer/models/project.py` | 1 day |
| Add project creation UI | `frontend/src/...` | 2 days |

### Phase 3: AWS Deployment (Priority: Medium)

| Task | Files | Effort |
|------|-------|--------|
| Create Terraform/CloudFormation templates | `infrastructure/` | 3 days |
| Set up VPC, subnets, security groups | `infrastructure/vpc.tf` | 1 day |
| Deploy RDS instances | `infrastructure/rds.tf` | 1 day |
| Set up ECS cluster and services | `infrastructure/ecs.tf` | 2 days |
| Configure ALB with HTTPS | `infrastructure/alb.tf` | 1 day |
| Set up CI/CD pipeline | `.github/workflows/deploy.yml` | 2 days |
| Migrate data and test | - | 2 days |

---

## Security Considerations

### Authentication & Authorization
- [ ] JWT tokens expire after 24 hours (configurable)
- [ ] Refresh tokens for seamless re-authentication
- [ ] Rate limiting on auth endpoints
- [ ] Permission checks on every WebSocket operation

### Container Security
- [ ] Resource limits on all containers (memory, CPU)
- [ ] Non-root users in project containers
- [ ] Read-only root filesystem where possible
- [ ] Network isolation between project containers
- [ ] Image allowlist (only approved templates)

### AWS Security
- [ ] Private subnets for ECS/RDS
- [ ] Security groups with minimal access
- [ ] IAM roles per service (least privilege)
- [ ] Secrets in AWS Secrets Manager
- [ ] TLS everywhere
- [ ] Encryption at rest (EBS, EFS, RDS)
- [ ] AWS WAF on ALB

### Data Protection
- [ ] Database backups (RDS automated)
- [ ] Project file backups (EFS to S3)
- [ ] Audit logging (project_activity table)

---

## Critical Files Reference

| File | Purpose |
|------|---------|
| `racketeer/adapters/websocket_adapter.py` | WebSocket handlers - add auth here |
| `racketeer/models/project.py` | Replace static registry with DB lookup |
| `foundry/main.py` | Add project/permission APIs |
| `doorman/main.py` | Add JWT verification API |
| `docker-compose.yml` | Current container configuration |
| `db/init.sql` | Unified database schema (all tables) |
| `foundry/services/image_builder.py` | Replace Docker build with CodeBuild (AWS) |
| `foundry/services/container_manager.py` | Swap local image tags for ECR URIs (AWS) |

---

## Questions for Team Discussion

1. **Container Resource Limits**: Is 512MB memory / 50% CPU sufficient for project containers?
2. **Idle Timeout**: Should containers auto-stop after 1 hour of inactivity? Configurable per user tier?
3. **Scaling Strategy**: Start with EC2 + Docker Compose, or go directly to ECS?
4. **Database**: Separate RDS instances or single instance with multiple databases?
5. **Multi-Region**: Is multi-region deployment needed for latency or redundancy?

---

*This is a living document. Update as implementation progresses.*

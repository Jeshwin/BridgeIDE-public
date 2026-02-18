# BridgeIDE Architecture & Implementation Plan

**Living Document for Team Reference**
*Last Updated: January 2026*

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
│  ┌─────────────────┐    ┌──────────────┐    ┌─────────────┐ │
│  │ Docker Daemon   │    │  users-db    │    │ projects-db │ │
│  │ (project        │    │  (PostgreSQL)│    │ (PostgreSQL)│ │
│  │  containers)    │    │  :5432       │    │  :5433      │ │
│  └─────────────────┘    └──────────────┘    └─────────────┘ │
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

### Option Comparison

| Option | Docker Socket | Auto-Scaling | Complexity | Monthly Cost |
|--------|--------------|--------------|------------|--------------|
| **ECS Fargate** | No | Excellent | Low | $150-500 |
| **ECS on EC2** | Yes | Good | Medium | $100-400 |
| **EKS (Kubernetes)** | Yes | Excellent | High | $300-800 |
| **EC2 + Docker Compose** | Yes | Manual | Low | $50-200 |
| **Lightsail** | Yes | Limited | Very Low | $40-160 |

### Recommended Architecture: Hybrid ECS

**Use Fargate for stateless services + EC2 for container orchestration**

```
                    ┌─────────────────────────────────────────────┐
                    │                   AWS VPC                    │
                    │                                              │
    Internet ──────►│  ┌─────────────┐                            │
                    │  │     ALB     │    ┌───────────────────┐   │
                    │  │   (HTTPS)   │    │  RDS PostgreSQL   │   │
                    │  └──────┬──────┘    │  - users-db       │   │
                    │         │           │  - projects-db    │   │
                    │         ▼           └───────────────────┘   │
                    │  ┌──────────────────────────────────────┐   │
                    │  │           ECS Cluster                 │   │
                    │  │                                       │   │
                    │  │  ┌──────────────┐   ┌──────────────┐  │   │
                    │  │  │   Fargate    │   │    EC2       │  │   │
                    │  │  │  - Frontend  │   │  - Foundry   │  │   │
                    │  │  │  - Doorman   │   │  + Docker    │  │   │
                    │  │  │  - Racketeer │   │  + Projects  │  │   │
                    │  │  └──────────────┘   └──────────────┘  │   │
                    │  └──────────────────────────────────────┘   │
                    │                                              │
                    │  ┌──────────────────────────────────────┐   │
                    │  │         EFS (Project Files)           │   │
                    │  └──────────────────────────────────────┘   │
                    └──────────────────────────────────────────────┘
```

### Why Hybrid?

- **Fargate** for Frontend, Doorman, Racketeer: No Docker socket needed, auto-scales easily
- **EC2** for Foundry: Requires Docker socket to create project containers
- **RDS** instead of container databases: Managed, automatic backups, Multi-AZ available
- **EFS** for project files: Shared across containers, persists across deployments

### Key AWS Components

| Component | AWS Service | Purpose |
|-----------|-------------|---------|
| Load Balancer | Application Load Balancer | HTTPS termination, WebSocket support |
| Compute (stateless) | ECS Fargate | Frontend, Doorman, Racketeer |
| Compute (Docker) | ECS on EC2 | Foundry + project containers |
| Database | RDS PostgreSQL | users-db, projects-db |
| File Storage | EFS | Project files |
| Secrets | Secrets Manager | JWT keys, DB passwords |
| Container Registry | ECR | Store Docker images |
| DNS | Route 53 | Domain management |
| CDN (optional) | CloudFront | Static asset caching |

### Cost Estimate (Monthly)

| Component | Service | Cost |
|-----------|---------|------|
| Application Load Balancer | ALB | ~$25 |
| ECS Fargate (3 services, 0.5 vCPU, 1GB each) | Fargate | ~$50-100 |
| ECS EC2 (2x t3.medium) | EC2 | ~$60-120 |
| RDS PostgreSQL (2x db.t3.micro) | RDS | ~$30 |
| EFS (50GB) | EFS | ~$15 |
| ECR | Container Registry | ~$5 |
| Data Transfer | Various | ~$20-50 |
| **Total** | | **$205-345/month** |

### WebSocket Considerations

For Racketeer's Socket.IO connections:
- Enable **sticky sessions** on ALB target group
- Use **connection draining** for graceful shutdowns
- Consider **Redis adapter** for Socket.IO if scaling horizontally

### Alternative: Simple EC2 Start

For initial deployment or tight budget, a single EC2 instance with Docker Compose works:

```bash
# On EC2 instance
docker compose -f docker-compose.production.yml up -d
```

**Pros:** Simple, cheap (~$50/month), full Docker socket access
**Cons:** No auto-scaling, single point of failure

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
| `racketeer/models/project.py` | Replace static registry |
| `foundry/main.py` | Add project/permission APIs |
| `doorman/main.py` | Add JWT verification API |
| `docker-compose.yml` | Current container configuration |
| `foundry/db/init.sql` | Projects database schema |
| `doorman/db/init.sql` | Users/permissions schema |

---

## Questions for Team Discussion

1. **Container Resource Limits**: Is 512MB memory / 50% CPU sufficient for project containers?
2. **Idle Timeout**: Should containers auto-stop after 1 hour of inactivity? Configurable per user tier?
3. **Scaling Strategy**: Start with EC2 + Docker Compose, or go directly to ECS?
4. **Database**: Separate RDS instances or single instance with multiple databases?
5. **Multi-Region**: Is multi-region deployment needed for latency or redundancy?

---

*This is a living document. Update as implementation progresses.*

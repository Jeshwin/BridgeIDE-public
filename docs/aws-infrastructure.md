# BridgeIDE AWS Infrastructure Architecture

**Last Updated:** March 2026
**Status:** Production-Ready Reference Architecture
**Target Environment:** AWS - Multi-AZ High Availability Setup

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Current Architecture Context](#current-architecture-context)
3. [Recommended AWS Architecture](#recommended-aws-architecture)
4. [AWS Service Breakdown](#aws-service-breakdown)
5. [Integration Patterns](#integration-patterns)
6. [Implementation Strategy](#implementation-strategy)
7. [Cost Estimation](#cost-estimation)
8. [Security & Compliance](#security--compliance)
9. [Monitoring & Observability](#monitoring--observability)
10. [Disaster Recovery & Backup](#disaster-recovery--backup)
11. [Migration Path](#migration-path-from-docker-compose)
12. [Open Questions & Next Steps](#open-questions--next-steps)
13. [Quick Reference](#quick-reference)

---

## Executive Summary

BridgeIDE is a collaborative IDE platform for Canvas LMS integration with a microservice-based architecture. The AWS deployment uses a **single EC2 instance** running Docker Compose for the main application services (Frontend, Doorman, Foundry), with **Racketeer and Cerberus on separate EC2 infrastructure** since they require direct Docker socket access for container lifecycle management. **Docker-in-Docker (DinD)** is used by Racketeer and Cerberus in place of any managed container build service, keeping the approach platform-agnostic and familiar to the team. The data layer uses **RDS Aurora PostgreSQL** and **ElastiCache Redis** as managed services. This architecture provides:

- **Simplicity**: Single EC2 instance for main services; easy to reason about and operate
- **Platform Agnostic**: DinD-based container management works identically on any Docker host, not tied to AWS-specific services
- **Managed Data Layer**: RDS and ElastiCache offload database/cache operations to AWS managed services
- **Familiar Tooling**: Docker SDK used directly by Racketeer and Cerberus, consistent with existing local development
- **Security**: Least-privilege IAM roles, secrets management, and network isolation via security groups

The architecture supports 5 containerized services (Frontend, Doorman, Foundry, Racketeer, Cerberus) plus external integrations with Canvas LMS and real-time WebSocket communication for IDE features.

---

## Current Architecture Context

### Docker Compose Services

| Service | Language | Purpose | Port | Critical Notes |
|---------|----------|---------|------|-----------------|
| **Frontend** | Node.js 20 (Next.js) | Web UI, IDE editor, Canvas integration | 3000 | WebSocket support needed for real-time |
| **Doorman** | Python 3.11 | Authentication, JWT tokens, Canvas OAuth | 3334 | Handles Canvas OAuth flow; stores user sessions |
| **Foundry** | Python | Project/environment management | 3335 | Creates project containers; manages Docker images |
| **Cerberus** | Node.js | Container lifecycle management, idle timeout | 3336 | Monitors container health; handles cleanup |
| **Racketeer** | Python | Container execution, shell/terminal interface | 3333 | Communicates with running project containers |
| **PostgreSQL** | 16-Alpine | Unified database | 5432 | All service data: users, projects, submissions |
| **Redis** | 7-Alpine | State store, pub/sub, container coordination | 6379 | Keyspace events enabled for lifecycle events |

### Key Architectural Characteristics

- **Two Networks**: `infra-network` (services), `sandbox-network` (project containers)
- **Docker Socket Access**: Foundry and Cerberus access `/var/run/docker.sock` for container management
- **Canvas Integration**: OAuth 2.0 flow; long-lived tokens for API calls
- **Health Checks**: All services have liveness/readiness probes
- **Volume Persistence**: `db-data` (PostgreSQL), `environments-data` (project environments)

---

## Recommended AWS Architecture

### High-Level Topology

```
┌─────────────────────────────────────────────────────────────┐
│                        Route 53 (DNS)                       │
│                  bridgeide.example.com                      │
└──────────────────────────┬──────────────────────────────────┘
                           │
                    (HTTPS via ACM)
                           │
┌──────────────────────────┴──────────────────────────────────┐
│          Application Load Balancer (Public Subnet)          │
│  Health checks, path-based routing, SSL termination         │
└─┬─────────────────────────────────────────────────────────┘
  │
  ├─→ Main EC2 Instance (Private Subnet)
  │   Docker Compose running:
  │   • Frontend (Next.js)       :3000
  │   • Doorman (Auth)           :3334
  │   • Foundry (Project Mgmt)   :3335
  │
  ├─→ Container Host EC2 Instance (Private Subnet)
  │   Docker Compose running:
  │   • Racketeer (Container Exec)  :3333  ─┐ Both require
  │   • Cerberus (Lifecycle Mgmt)   :3336  ─┘ Docker socket
  │   • DinD sidecar (Docker daemon for sandboxed container ops)
  │   • Project sandbox containers (dynamic, user workspaces)
  │
  ├─→ RDS Aurora PostgreSQL (Private Subnet)
  │   • Primary in AZ-A
  │   • Standby in AZ-B
  │   • Automated backups, PITR
  │
  ├─→ ElastiCache Redis (Private Subnet)
  │   • Multi-AZ with automatic failover
  │   • Keyspace events for lifecycle coordination
  │
  ├─→ S3 (Submissions, Exports, ALB Logs)
  │   • Versioning enabled
  │   • Server-side encryption
  │
  ├─→ ECR (Container Image Registry)
  │   • Private registry for service images
  │   • Image scanning enabled
  │
  └─→ CloudWatch (Logs, Metrics, Alarms)
      • Centralized logging from both EC2 instances
      • Custom metrics
      • Distributed tracing (X-Ray)
```

---

## AWS Service Breakdown

### 1. Amazon EC2 (Elastic Compute Cloud)

**What it does:** Virtual servers that run Docker Compose workloads directly, giving full control over the container runtime and host filesystem.

**Why it's relevant to BridgeIDE:**
- **Main instance** runs Frontend, Doorman, and Foundry via Docker Compose
- **Container host instance** runs Racketeer, Cerberus, and DinD — services that need direct Docker socket access
- Familiar operational model; same Docker Compose files used in local development work on EC2 with minimal changes
- No proprietary container orchestration layer to learn or maintain

#### Recommended Configuration

**Main Instance (Frontend + Doorman + Foundry)**

| Parameter | Value |
|-----------|-------|
| Instance type | `t3.medium` (2 vCPU, 4 GB RAM) — upgrade to `t3.large` at peak |
| AMI | Amazon Linux 2023 |
| Storage | 30 GB gp3 EBS (OS + Docker images) |
| Subnet | Private subnet (no public IP) |
| Security Group | `sg-main-app` — accepts traffic from ALB only |

```bash
# User data: bootstrap Docker and start services
#!/bin/bash
dnf install -y docker
systemctl enable --now docker
usermod -aG docker ec2-user

# Install Docker Compose plugin
mkdir -p /usr/local/lib/docker/cli-plugins
curl -SL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64 \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
chmod +x /usr/local/lib/docker/cli-plugins/docker-compose

# Pull and start services
aws ecr get-login-password --region us-west-2 | \
  docker login --username AWS --password-stdin <account-id>.dkr.ecr.us-west-2.amazonaws.com
docker compose -f /opt/bridgeide/docker-compose.prod.yml up -d
```

**Container Host Instance (Racketeer + Cerberus + DinD)**

| Parameter | Value |
|-----------|-------|
| Instance type | `t3.large` (2 vCPU, 8 GB RAM) — more RAM for concurrent sandboxes |
| AMI | Amazon Linux 2023 |
| Storage | 100 GB gp3 EBS (sandbox container images + workspace volumes) |
| Subnet | Private subnet (no public IP) |
| Security Group | `sg-container-host` — accepts traffic from ALB (Racketeer port) and main instance (internal calls) |

#### Docker-in-Docker (DinD) for Container Management

Racketeer and Cerberus use the Docker SDK to create, run, and manage student sandbox containers. On the container host, a **DinD sidecar** provides an isolated Docker daemon that Racketeer and Cerberus connect to via TCP, keeping sandbox containers separate from the host daemon.

```yaml
# docker-compose.prod.yml (container host)
services:
  dind:
    image: docker:dind
    privileged: true
    environment:
      DOCKER_TLS_CERTDIR: ""   # Disable TLS for internal-only socket
    volumes:
      - dind-data:/var/lib/docker
      - sandbox-volumes:/sandboxes
    networks:
      - infra-network

  racketeer:
    image: <account-id>.dkr.ecr.us-west-2.amazonaws.com/bridgeide-racketeer:latest
    environment:
      DOCKER_HOST: tcp://dind:2375   # Connect to DinD daemon, not host socket
    depends_on:
      - dind
    networks:
      - infra-network
      - sandbox-network

  cerberus:
    image: <account-id>.dkr.ecr.us-west-2.amazonaws.com/bridgeide-cerberus:latest
    environment:
      DOCKER_HOST: tcp://dind:2375
    depends_on:
      - dind
    networks:
      - infra-network

volumes:
  dind-data:
  sandbox-volumes:

networks:
  infra-network:
  sandbox-network:
```

**Why DinD over CodeBuild or other managed services:**
- Platform-agnostic: the same `DOCKER_HOST=tcp://dind:2375` pattern works on any Docker host, not just AWS
- Team already familiar with the Docker SDK used by Racketeer and Cerberus
- Sandbox containers remain isolated from the host daemon (better security boundary)
- No per-build cost or cold-start latency

**Cost Considerations:**
- `t3.medium` (main): ~$30/month
- `t3.large` (container host): ~$60/month
- EBS storage: ~$0.08/GB-month (30 GB + 100 GB ≈ $10/month)
- **Total EC2:** ~$100/month

---

### 2. Application Load Balancer (ALB)

**What it does:** Routes incoming HTTPS traffic to the correct EC2 instance based on path, terminates SSL/TLS, and performs health checks.

**Why it's relevant to BridgeIDE:**
- Single public HTTPS endpoint for all services across two EC2 instances
- Path-based routing separates main app services from container host services
- Handles WebSocket traffic for IDE real-time features (Racketeer terminal connections)
- SSL/TLS termination via ACM certificates
- Health checks on each target

#### Recommended Configuration

**Listener Configuration:**

| Port | Protocol | Target | Rule |
|------|----------|--------|------|
| 443 | HTTPS | See below | All traffic (ACM cert) |
| 80 | HTTP | → 443 | Redirect to HTTPS |

**Path-Based Routing:**

| Path | Target Group | Instance | Service |
|------|--------------|----------|---------|
| `/` (default) | `bridgeide-frontend` | Main EC2 | Frontend (Next.js) |
| `/api/doorman/*` | `bridgeide-doorman` | Main EC2 | Doorman (Auth) |
| `/api/foundry/*` | `bridgeide-foundry` | Main EC2 | Foundry (Projects) |
| `/api/racketeer/*` | `bridgeide-racketeer` | Container Host EC2 | Racketeer (Container Exec) |

> Note: Cerberus is an internal background service and is not exposed via the ALB. It communicates directly with Racketeer and Redis within the private subnet.

**Target Group Configuration:**

```yaml
targetGroups:
  - name: bridgeide-frontend
    protocol: HTTP
    port: 3000
    targetType: instance   # EC2 instance target
    vpcId: vpc-bridgeide
    healthCheckPath: /health
    healthCheckIntervalSeconds: 30
    healthCheckTimeoutSeconds: 5
    healthyThresholdCount: 2
    unhealthyThresholdCount: 3
    stickynessEnabled: true
    stickynessType: lb_cookie
    stickinessDuration: 86400  # 24 hours for WebSocket persistence

  - name: bridgeide-doorman
    protocol: HTTP
    port: 3334
    targetType: instance
    healthCheckPath: /health
    healthCheckIntervalSeconds: 30
    matcher: "200"

  - name: bridgeide-foundry
    protocol: HTTP
    port: 3335
    targetType: instance
    healthCheckPath: /health

  - name: bridgeide-racketeer
    protocol: HTTP
    port: 3333
    targetType: instance   # Points to the container host EC2
    healthCheckPath: /health
    stickynessEnabled: true
    stickynessType: lb_cookie
    stickinessDuration: 86400  # Required for persistent WebSocket terminal sessions
```

**WebSocket Support:**
- ALB natively supports WebSocket upgrades (requires HTTP/1.1)
- Set `Connection: Upgrade` header handling in target groups
- Sticky sessions recommended for maintaining connections
- Idle timeout: 60 seconds (adjust based on IDE activity patterns)

**SSL/TLS Certificate (ACM):**

```yaml
certificateArn: arn:aws:acm:us-west-2:<account-id>:certificate/<cert-id>
domainName: bridgeide.example.com
validationMethod: DNS  # Recommended
sslPolicy: ELBSecurityPolicy-TLS-1-2-2017-01
```

**ALB Attributes:**

```yaml
attributes:
  - accessLogs.s3.enabled: true
  - accessLogs.s3.bucket: bridgeide-alb-logs
  - idle_timeout.connection_termination.enabled: true
  - idle_timeout.connection.timeout: 60
  - deletion_protection.enabled: true  # Prevents accidental deletion
```

**Cost Considerations:**
- ALB pricing: ~$16/month + $0.006 per LCU (Load Capacity Unit)
- LCUs based on traffic volume (typical: $5-20/month)
- Total ALB: ~$20-40/month

---

### 3. Amazon RDS (Relational Database Service)

**What it does:** Managed PostgreSQL database with automated backups, failover, and replication.

**Why it's relevant to BridgeIDE:**
- Replaces self-managed PostgreSQL 16 container
- Automated Multi-AZ failover (RPO < 1 second)
- Automated backups (35-day retention)
- Point-in-time recovery (PITR) to any second
- Performance insights and enhanced monitoring
- Automatic patching during maintenance windows

#### Recommended Configuration

**Engine:** Amazon Aurora PostgreSQL-Compatible Edition (PostgreSQL 16)
- Higher availability than standard RDS (99.95% vs 99.95%)
- Storage auto-scaling up to 128 TB
- Read replicas for scaling read operations
- Better performance for multi-version concurrency

**Instance Class:**
- Primary: `db.t4g.small` (2 vCPU, 2 GB RAM)
- Standby: `db.t4g.small` (automatic failover)
- Upgrade to `db.t4g.medium` if exceeding 5,000 connections or high query load

**Multi-AZ Deployment:**

```yaml
engine: aurora-postgresql
engineVersion: "16.1"
dbClusterIdentifier: bridgeide-cluster
dbInstanceClass: db.t4g.small
multiAz: true
storageEncrypted: true
storageType: aurora
allocatedStorage: null  # Aurora auto-scales
maxAllocatedStorage: 128  # Auto-scaling up to 128 GB

# Backups
backupRetentionPeriod: 35
preferredBackupWindow: "03:00-04:00"  # UTC
preferredMaintenanceWindow: "sun:04:00-sun:05:00"  # UTC

# Performance
enablePerformanceInsights: true
performanceInsightsRetentionPeriod: 7
enableEnhancedMonitoring: true
monitoringInterval: 60  # CloudWatch metrics every 60s
monitoringRoleArn: arn:aws:iam::<account-id>:role/rds-monitoring-role

# Network
dbSubnetGroupName: bridgeide-db-subnet-group
vpcSecurityGroupIds:
  - sg-rds-postgres  # Only EC2 instances can connect
publiclyAccessible: false
```

**Database Schema:**
- Create schemas for: `users`, `projects`, `submissions`, `canvas_integrations`
- Implement row-level security for multi-tenant isolation
- Enable logical replication for CDC (Change Data Capture) if needed

**Read Replicas (Optional):**
```yaml
# Create 1 read replica in a different AZ for scaling read-heavy operations
readReplicaIdentifier: bridgeide-read-replica-1
sourceDBInstanceIdentifier: bridgeide-cluster
dbInstanceClass: db.t4g.small
availabilityZone: us-west-2b
```

**Parameter Group Customization:**

```sql
-- Log queries > 1s for performance analysis
log_min_duration_statement = 1000

-- Enable query plan logging
log_statement = "mod"

-- Connection pooling settings
max_connections = 500

-- Slow query logging
log_min_query_duration = 0
log_duration = on

-- Archive WAL logs for backup recovery
wal_level = replica
archive_mode = on
archive_command = 'aws s3 cp %p s3://bridgeide-wal-archive/%f'
```

**Cost Considerations:**
- Aurora PostgreSQL `db.t4g.small`: ~$0.11/hour (~$80/month)
- Storage: ~$0.20/GB-month (typical: 10-50 GB = $2-10/month)
- Backup storage: ~$0.095/GB-month (typically free within 35-day retention)
- Read replica (if added): Additional ~$80/month
- **Total RDS:** ~$90-100/month baseline

---

### 4. Amazon ElastiCache (Redis)

**What it does:** Managed Redis cluster for session storage, pub/sub, and distributed coordination.

**Why it's relevant to BridgeIDE:**
- Replaces self-managed Redis 7 container
- Multi-AZ automatic failover
- Persistence enabled (RDB snapshots + AOF logs)
- Keyspace event notifications for container lifecycle events
- Pub/sub for real-time coordination between services

#### Recommended Configuration

**Engine:** Redis 7.x
- Latest version with performance improvements
- Supports cluster mode for horizontal scaling

**Cluster Configuration:**

```yaml
engine: redis
engineVersion: "7.0"
cacheNodeType: cache.r6g.large
numCacheClusters: 3  # Cluster mode disabled (recommended for Cerberus keyspace events)
port: 6379
parameterGroupName: bridgeide-redis-params
cacheSubnetGroupName: bridgeide-cache-subnet-group
vpcSecurityGroupIds:
  - sg-elasticache-redis
multiAzEnabled: true
automaticFailover: true
transitEncryptionEnabled: true
authToken: ${REDIS_AUTH_TOKEN}  # 16+ character random string
atRestEncryptionEnabled: true
notificationTopicArn: arn:aws:sns:us-west-2:<account-id>:elasticache-notifications
snapshotRetentionLimit: 5
snapshotWindow: "04:00-05:00"
preferredMaintenanceWindow: "sun:05:00-sun:06:00"
logDeliveryConfigurations:
  - logType: slow-log
    destinationType: cloudwatch-logs
    enabled: true
    logGroupName: /aws/elasticache/bridgeide/slow-log
  - logType: engine-log
    destinationType: cloudwatch-logs
    enabled: true
    logGroupName: /aws/elasticache/bridgeide/engine-log
```

**Parameter Group Configuration:**

```ini
# Keyspace event notifications (for Cerberus lifecycle events)
notify-keyspace-events = Ex

# Memory management
maxmemory-policy = allkeys-lru
timeout = 300

# Persistence
appendonly = yes
appendfsync = everysec

# Logging
loglevel = notice

# Cluster
cluster-node-timeout = 15000
cluster-replica-validity-factor = 10
```

**Security:**

```yaml
# ElastiCache Auth (ACL groups)
acls:
  - name: default-acl
    usernames:
      - default
  - name: app-acl
    usernames:
      - cerberus
      - racketeer
    commands:
      - "*"  # Full access for application
    patterns:
      - "*"  # All keys

authTokenEnabled: true
authTokenString: ${REDIS_AUTH_TOKEN}
```

**Monitoring:**

```yaml
enableLogging: true
loggingConfiguration:
  slowLog:
    enabled: true
    logGroupName: /aws/elasticache/bridgeide-slow-log
    retentionDays: 7
  engineLog:
    enabled: true
    logGroupName: /aws/elasticache/bridgeide-engine-log
    retentionDays: 7
```

**Cost Considerations:**
- `cache.r6g.large` (8 GB): ~$0.238/hour each (~$57/month × 3 nodes = $171/month)
- Backup storage: ~$0.095/GB-month
- **Total ElastiCache:** ~$180-200/month

---

### 5. Amazon ECR (Elastic Container Registry)

**What it does:** Private Docker image registry for pushing, storing, and pulling container images.

**Why it's relevant to BridgeIDE:**
- Stores Docker images for 5 services
- Integrated with EC2 instances via `docker compose pull` on deployment
- Image scanning for vulnerabilities (CVE detection)
- Lifecycle policies for automatic cleanup
- IAM-based access control

#### Recommended Configuration

**Repository Setup:**

```yaml
repositories:
  - name: bridgeide-frontend
    imageScanOnPush: true
    imageTagMutability: IMMUTABLE
    encryptionConfiguration:
      encryptionType: KMS
      kmsKey: arn:aws:kms:us-west-2:<account-id>:key/<key-id>
    lifecyclePolicy:
      rules:
        - rulePriority: 1
          description: Keep last 10 production images
          selection:
            tagStatus: tagged
            tagPrefixList:
              - "v"
            countType: imageCountMoreThan
            countNumber: 10
          action:
            type: expire
        - rulePriority: 2
          description: Remove untagged images after 7 days
          selection:
            tagStatus: untagged
            countType: sinceImagePushed
            countUnit: days
            countNumber: 7
          action:
            type: expire

  - name: bridgeide-doorman
    # Same configuration as frontend

  - name: bridgeide-foundry
    # Same configuration as frontend

  - name: bridgeide-racketeer
    # Same configuration as frontend

  - name: bridgeide-cerberus
    # Same configuration as frontend
```

**Image Tagging Strategy:**

```bash
# Production releases
<account-id>.dkr.ecr.us-west-2.amazonaws.com/bridgeide-frontend:v1.2.3
<account-id>.dkr.ecr.us-west-2.amazonaws.com/bridgeide-frontend:latest

# Development builds
<account-id>.dkr.ecr.us-west-2.amazonaws.com/bridgeide-frontend:dev-abc123def

# Semantic versioning with build metadata
<account-id>.dkr.ecr.us-west-2.amazonaws.com/bridgeide-frontend:v1.2.3+build.456
```

**IAM Policy for EC2 Instance Role (ECR Pull):**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ecr:GetAuthorizationToken",
        "ecr:BatchGetImage",
        "ecr:GetDownloadUrlForLayer"
      ],
      "Resource": "arn:aws:ecr:us-west-2:<account-id>:repository/bridgeide-*"
    }
  ]
}
```

**Cost Considerations:**
- Storage: ~$0.10/GB-month (typical: 5 images × 500 MB = $2.50/month)
- Data transfer out: ~$0.02/GB (to EC2 in same region: free)
- **Total ECR:** ~$3-5/month

---

### 6. Amazon VPC (Virtual Private Cloud)

**What it does:** Network isolation, subnets, routing, and security groups for all AWS resources.

**Why it's relevant to BridgeIDE:**
- Isolates application from internet
- Defines public/private subnets across AZs
- Controls east-west traffic between services
- Provides network ACLs and security groups

#### Recommended Configuration

**VPC Layout:**

```
bridgeide-vpc (CIDR: 10.0.0.0/16)
│
├─ Availability Zone A (us-west-2a)
│  ├─ Public Subnet A (10.0.1.0/24)
│  │  └─ ALB ENI
│  │  └─ NAT Gateway (route to IGW)
│  │
│  └─ Private Subnet A (10.0.11.0/24)
│     ├─ Main EC2 Instance (Frontend, Doorman, Foundry)
│     ├─ Container Host EC2 Instance (Racketeer, Cerberus, DinD)
│     ├─ RDS Primary
│     └─ ElastiCache Primary Node
│
└─ Availability Zone B (us-west-2b)
   ├─ Public Subnet B (10.0.2.0/24)
   │  └─ ALB ENI (multi-AZ required for ALB)
   │
   └─ Private Subnet B (10.0.12.0/24)
      ├─ RDS Standby (automatic failover from AZ-A)
      └─ ElastiCache Replica (automatic failover from AZ-A)
```

**Security Groups:**

```yaml
securityGroups:
  # ALB Security Group
  sg-alb:
    name: bridgeide-alb-sg
    vpcId: vpc-bridgeide
    ingressRules:
      - protocol: tcp
        fromPort: 80
        toPort: 80
        cidrIp: 0.0.0.0/0
        description: "Allow HTTP from internet"
      - protocol: tcp
        fromPort: 443
        toPort: 443
        cidrIp: 0.0.0.0/0
        description: "Allow HTTPS from internet"
    egressRules:
      - protocol: tcp
        fromPort: 3000
        toPort: 3000
        destinationSecurityGroupId: sg-main-app
        description: "Frontend (main EC2)"
      - protocol: tcp
        fromPort: 3333
        toPort: 3336
        destinationSecurityGroupId: sg-main-app
        description: "Doorman, Foundry (main EC2)"
      - protocol: tcp
        fromPort: 3333
        toPort: 3333
        destinationSecurityGroupId: sg-container-host
        description: "Racketeer (container host EC2)"

  # Main EC2 Instance Security Group (Frontend, Doorman, Foundry)
  sg-main-app:
    name: bridgeide-main-app-sg
    vpcId: vpc-bridgeide
    ingressRules:
      - protocol: tcp
        fromPort: 3000
        toPort: 3000
        sourceSecurityGroupId: sg-alb
        description: "From ALB - Frontend"
      - protocol: tcp
        fromPort: 3334
        toPort: 3335
        sourceSecurityGroupId: sg-alb
        description: "From ALB - Doorman and Foundry"
      - protocol: tcp
        fromPort: 22
        toPort: 22
        cidrIp: 10.0.0.0/16
        description: "SSH from within VPC only (via bastion or SSM)"
    egressRules:
      - protocol: -1
        cidrIp: 0.0.0.0/0
        description: "All outbound (Canvas API calls, ECR, package updates)"

  # Container Host EC2 Security Group (Racketeer, Cerberus, DinD)
  sg-container-host:
    name: bridgeide-container-host-sg
    vpcId: vpc-bridgeide
    ingressRules:
      - protocol: tcp
        fromPort: 3333
        toPort: 3333
        sourceSecurityGroupId: sg-alb
        description: "From ALB - Racketeer"
      - protocol: tcp
        fromPort: 3333
        toPort: 3336
        sourceSecurityGroupId: sg-main-app
        description: "Internal calls from main app instance"
      - protocol: tcp
        fromPort: 22
        toPort: 22
        cidrIp: 10.0.0.0/16
        description: "SSH from within VPC only"
    egressRules:
      - protocol: -1
        cidrIp: 0.0.0.0/0
        description: "All outbound (ECR image pulls, Canvas API, package updates)"

  # RDS Security Group
  sg-rds-postgres:
    name: bridgeide-rds-postgres-sg
    vpcId: vpc-bridgeide
    ingressRules:
      - protocol: tcp
        fromPort: 5432
        toPort: 5432
        sourceSecurityGroupId: sg-main-app
        description: "From main app EC2 instance"
      - protocol: tcp
        fromPort: 5432
        toPort: 5432
        sourceSecurityGroupId: sg-container-host
        description: "From container host EC2 instance"

  # ElastiCache Security Group
  sg-elasticache-redis:
    name: bridgeide-elasticache-redis-sg
    vpcId: vpc-bridgeide
    ingressRules:
      - protocol: tcp
        fromPort: 6379
        toPort: 6379
        sourceSecurityGroupId: sg-main-app
        description: "From main app EC2 instance"
      - protocol: tcp
        fromPort: 6379
        toPort: 6379
        sourceSecurityGroupId: sg-container-host
        description: "From container host EC2 instance"
```

**Route Tables:**

```yaml
# Public Route Table (for ALB subnets)
publicRouteTable:
  name: bridgeide-public-rt
  vpcId: vpc-bridgeide
  routes:
    - destination: 10.0.0.0/16
      target: local
      description: "Local VPC traffic"
    - destination: 0.0.0.0/0
      target: igw-bridgeide
      description: "Internet gateway"
  associations:
    - subnetId: subnet-public-a
    - subnetId: subnet-public-b

# Private Route Table (for EC2 instance subnets)
privateRouteTable:
  name: bridgeide-private-rt
  vpcId: vpc-bridgeide
  routes:
    - destination: 10.0.0.0/16
      target: local
      description: "Local VPC traffic"
    - destination: 0.0.0.0/0
      target: nat-gateway-a
      description: "NAT gateway for outbound internet"
  associations:
    - subnetId: subnet-private-a
    - subnetId: subnet-private-b
```

**VPC Endpoints (Optional):**

```yaml
# S3 Gateway Endpoint (no charge)
s3Endpoint:
  serviceName: com.amazonaws.us-west-2.s3
  vpcId: vpc-bridgeide
  routeTableIds:
    - rtb-private
  policyDocument: |
    {
      "Statement": [
        {
          "Effect": "Allow",
          "Principal": "*",
          "Action": "s3:*",
          "Resource": [
            "arn:aws:s3:::bridgeide-*",
            "arn:aws:s3:::bridgeide-*/*"
          ]
        }
      ]
    }

# CloudWatch Logs Interface Endpoint (optional, for private logging)
logsEndpoint:
  serviceName: com.amazonaws.us-west-2.logs
  vpcId: vpc-bridgeide
  subnetIds:
    - subnet-private-a
    - subnet-private-b
  securityGroupIds:
    - sg-vpc-endpoints
```

**Cost Considerations:**
- VPC: Free
- NAT Gateway: ~$32/month per NAT gateway + $0.045/GB processed
- VPC Endpoints: Free (S3), ~$7.20/month per Interface endpoint
- **Total VPC:** ~$0-100/month depending on NAT usage

---

### 7. AWS Secrets Manager & Systems Manager Parameter Store

**What it does:** Stores and rotates sensitive credentials and configuration.

**Why it's relevant to BridgeIDE:**
- Stores Canvas OAuth client secret
- Stores JWT encryption keys
- Stores database passwords
- Stores Redis authentication token
- Rotates credentials automatically

#### Recommended Configuration

**Secrets Manager Secrets:**

```yaml
secrets:
  # Canvas OAuth Credentials
  - name: /bridgeide/canvas-client-secret
    description: Canvas LMS OAuth 2.0 client secret
    secretString: |
      {
        "clientId": "10000000000003",
        "clientSecret": "YOUR_CANVAS_SECRET_HERE",
        "baseUrl": "https://bridge-canvas.duckdns.org",
        "redirectUri": "https://bridgeide.example.com/api/doorman/auth/canvas/callback"
      }
    rotationRules:
      automaticallyAfterDays: 365  # Annual rotation
      rotationLambdaFunctionArn: arn:aws:lambda:us-west-2:<account-id>:function/rotate-canvas-secret

  # JWT Encryption Keys
  - name: /bridgeide/jwt-keys
    description: JWT signing and encryption keys
    secretString: |
      {
        "signingKey": "YOUR_SIGNING_KEY_HERE",
        "encryptionKey": "YOUR_ENCRYPTION_KEY_HERE",
        "algorithm": "HS256"
      }
    rotationRules:
      automaticallyAfterDays: 90  # Quarterly rotation

  # Doorman Secret Key
  - name: /bridgeide/doorman-secret-key
    description: Doorman service secret key
    secretString: "YOUR_DOORMAN_SECRET_KEY_HERE"
    rotationRules:
      automaticallyAfterDays: 180

  # Cerberus Internal Token
  - name: /bridgeide/cerberus-internal-token
    description: Internal token for Cerberus service-to-service communication
    secretString: "YOUR_CERBERUS_TOKEN_HERE"
    rotationRules:
      automaticallyAfterDays: 90

  # Redis Auth Token
  - name: /bridgeide/redis-auth-token
    description: ElastiCache Redis authentication token
    secretString: "YOUR_REDIS_AUTH_TOKEN_HERE"
    rotationRules:
      automaticallyAfterDays: 180

  # RDS Master Password
  - name: /bridgeide/rds-master-password
    description: RDS Aurora PostgreSQL master password
    secretString: "YOUR_RDS_PASSWORD_HERE"
    rotationRules:
      automaticallyAfterDays: 90
      rotationLambdaFunctionArn: arn:aws:lambda:us-west-2:<account-id>:function/rotate-rds-secret
      excludeCharacters: "/@\\\""
```

**Parameter Store Configuration:**

```yaml
parameters:
  # Non-sensitive service URLs
  - name: /bridgeide/racketeer-url
    type: String
    value: http://racketeer:3333
    tier: Standard

  - name: /bridgeide/doorman-url
    type: String
    value: http://doorman:3334
    tier: Standard

  - name: /bridgeide/foundry-url
    type: String
    value: http://foundry:3335
    tier: Standard

  - name: /bridgeide/cerberus-url
    type: String
    value: http://cerberus:3336
    tier: Standard

  # Feature flags
  - name: /bridgeide/feature-canvas-integration
    type: String
    value: "true"
    tier: Standard

  - name: /bridgeide/feature-real-time-collaboration
    type: String
    value: "true"
    tier: Standard

  # Operational settings
  - name: /bridgeide/idle-timeout-seconds
    type: String
    value: "600"  # 10 minutes
    tier: Standard

  - name: /bridgeide/due-date-poll-interval-seconds
    type: String
    value: "300"  # 5 minutes
    tier: Standard

  # Canvas API settings
  - name: /bridgeide/canvas-base-url
    type: String
    value: "https://bridge-canvas.duckdns.org"
    tier: Standard

  - name: /bridgeide/canvas-api-version
    type: String
    value: "v1"
    tier: Standard
```

**IAM Policy for EC2 Instance Role:**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "secretsmanager:GetSecretValue"
      ],
      "Resource": [
        "arn:aws:secretsmanager:us-west-2:<account-id>:secret:/bridgeide/*"
      ]
    },
    {
      "Effect": "Allow",
      "Action": [
        "ssm:GetParameter",
        "ssm:GetParameters",
        "ssm:GetParametersByPath"
      ],
      "Resource": [
        "arn:aws:ssm:us-west-2:<account-id>:parameter/bridgeide/*"
      ]
    },
    {
      "Effect": "Allow",
      "Action": [
        "kms:Decrypt"
      ],
      "Resource": [
        "arn:aws:kms:us-west-2:<account-id>:key/*"
      ],
      "Condition": {
        "StringEquals": {
          "kms:ViaService": "secretsmanager.us-west-2.amazonaws.com"
        }
      }
    }
  ]
}
```

**Cost Considerations:**
- Secrets Manager: $0.40/secret/month + $0.05 per API call (typical: 10 secrets × $0.40 + 50k calls × $0.05/million = $4-10/month)
- Parameter Store Standard tier: Free (up to 10,000 parameters)
- **Total Secrets & Parameters:** ~$5-10/month

---

### 8. Amazon S3 (Simple Storage Service)

**What it does:** Object storage for files, with versioning, encryption, and lifecycle policies.

**Why it's relevant to BridgeIDE:**
- Stores student submission artifacts
- Stores exported project data
- Stores CloudFront static assets (frontend)
- Stores RDS WAL archives (optional)
- Stores ALB access logs

#### Recommended Configuration

**S3 Bucket Setup:**

```yaml
buckets:
  # Main application data bucket
  - name: bridgeide-data-us-west-2
    region: us-west-2
    versioningConfiguration:
      status: Enabled
    serverSideEncryptionConfiguration:
      sseAlgorithm: aws:kms
      kmsMasterKeyId: arn:aws:kms:us-west-2:<account-id>:key/<key-id>
    publicAccessBlockConfiguration:
      blockPublicAcls: true
      blockPublicPolicy: true
      ignorePublicAcls: true
      restrictPublicBuckets: true
    corsConfiguration:
      corsRules:
        - allowedMethods:
            - GET
            - POST
          allowedOrigins:
            - "https://bridgeide.example.com"
          allowedHeaders:
            - "*"
          exposeHeaders:
            - ETag
          maxAgeSeconds: 3000
    lifecycleConfiguration:
      rules:
        - id: archive-old-submissions
          prefix: submissions/
          transitions:
            - days: 90
              storageClass: STANDARD_IA
            - days: 180
              storageClass: GLACIER
          expiration:
            days: 2555  # 7 years (FERPA requirement)
        - id: cleanup-old-versions
          noncurrentVersionTransitions:
            - noncurrentDays: 30
              storageClass: GLACIER
          noncurrentVersionExpiration:
            days: 90
    notificationConfiguration:
      queueConfigurations:
        - events:
            - s3:ObjectCreated:*
          queueArn: arn:aws:sqs:us-west-2:<account-id>:bridgeide-s3-events
    loggingConfiguration:
      destinationBucketName: bridgeide-logs
      logFilePrefix: s3-access-logs/

  # CloudFront and static assets bucket
  - name: bridgeide-static-us-west-2
    region: us-west-2
    versioningConfiguration:
      status: Enabled
    serverSideEncryptionConfiguration:
      sseAlgorithm: AES256  # CloudFront compatible
    publicAccessBlockConfiguration:
      blockPublicAcls: true
      blockPublicPolicy: true
      ignorePublicAcls: true
      restrictPublicBuckets: true
    lifecycleConfiguration:
      rules:
        - id: cleanup-old-builds
          prefix: builds/
          noncurrentVersionExpiration:
            days: 30
          expiration:
            days: 365

  # ALB access logs bucket
  - name: bridgeide-alb-logs
    region: us-west-2
    serverSideEncryptionConfiguration:
      sseAlgorithm: AES256
    publicAccessBlockConfiguration:
      blockPublicAcls: true
      blockPublicPolicy: true
      ignorePublicAcls: true
      restrictPublicBuckets: true
    lifecycleConfiguration:
      rules:
        - id: cleanup-old-logs
          expiration:
            days: 90
```

**IAM Policy for EC2 Instance Role (S3 Access):**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:PutObject",
        "s3:DeleteObject"
      ],
      "Resource": "arn:aws:s3:::bridgeide-data-*/*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "s3:ListBucket"
      ],
      "Resource": "arn:aws:s3:::bridgeide-data-*"
    }
  ]
}
```

**CloudFront Distribution (for static assets):**

```yaml
distribution:
  enabled: true
  defaultRootObject: index.html
  comment: BridgeIDE frontend static assets
  defaultCacheBehavior:
    allowedMethods:
      - GET
      - HEAD
      - OPTIONS
    cachedMethods:
      - GET
      - HEAD
    compress: true
    defaultTtl: 86400  # 1 day
    maxTtl: 31536000   # 1 year
    viewerProtocolPolicy: redirect-to-https
    forwardedValues:
      queryString: false
      headers:
        - Accept
        - Accept-Charset
        - Accept-Language
  origins:
    - domainName: bridgeide-static-us-west-2.s3.us-west-2.amazonaws.com
      s3OriginConfig:
        originAccessIdentity: origin-access-identity/cloudfront/<id>
  viewerCertificate:
    acmCertificateArn: arn:aws:acm:us-east-1:<account-id>:certificate/<id>
    sslSupportMethod: sni-only
    minimumProtocolVersion: TLSv1.2_2021
  domainNames:
    - cdn.bridgeide.example.com
```

**Cost Considerations:**
- S3 Storage: ~$0.023/GB/month (typical: 100 GB submissions = $2.30/month)
- S3 Data Transfer Out: ~$0.09/GB (CloudFront origin: free)
- CloudFront: ~$0.085/GB + $0.01/10k requests (typical: 1 GB/month = $10-20/month)
- **Total S3 + CloudFront:** ~$15-30/month

---

### 9. AWS Route 53

**What it does:** DNS management with health checks and routing policies.

**Why it's relevant to BridgeIDE:**
- Maps `bridgeide.example.com` to ALB
- Health-based routing (optional)
- Automatic failover (optional)

#### Recommended Configuration

**Hosted Zone:**

```yaml
hostedZone:
  name: bridgeide.example.com
  type: Public
  comment: BridgeIDE application domain
  tags:
    - key: Environment
      value: production
    - key: Application
      value: bridgeide
```

**DNS Records:**

```yaml
records:
  # Main application endpoint
  - name: bridgeide.example.com
    type: A
    aliasTarget:
      hostedZoneId: Z35SXDOTRQ7X7K  # ALB hosted zone ID for us-west-2
      dnsName: bridgeide-alb-123456789.us-west-2.elb.amazonaws.com
      evaluateTargetHealth: true
    comment: "ALB for main application"

  # CDN for static assets
  - name: cdn.bridgeide.example.com
    type: A
    aliasTarget:
      hostedZoneId: Z2FDTNDATAQYW2  # CloudFront distribution ID
      dnsName: d111111abcdef8.cloudfront.net
      evaluateTargetHealth: false
    comment: "CloudFront distribution for static assets"

  # Admin dashboard (optional)
  - name: admin.bridgeide.example.com
    type: A
    aliasTarget:
      hostedZoneId: Z35SXDOTRQ7X7K
      dnsName: bridgeide-alb-123456789.us-west-2.elb.amazonaws.com
      evaluateTargetHealth: true
    comment: "Admin portal"

  # API endpoint (optional, for external integrations)
  - name: api.bridgeide.example.com
    type: A
    aliasTarget:
      hostedZoneId: Z35SXDOTRQ7X7K
      dnsName: bridgeide-alb-123456789.us-west-2.elb.amazonaws.com
      evaluateTargetHealth: true
    comment: "API endpoint for external integrations"

  # SPF record (if sending email)
  - name: bridgeide.example.com
    type: TXT
    ttl: 300
    resourceRecords:
      - "v=spf1 include:amazonses.com ~all"
    comment: "SPF record for SES"
```

**Health Checks (Optional):**

```yaml
healthChecks:
  - name: bridgeide-alb-health
    type: HTTP
    ipAddress: ALB_IP_ADDRESS
    port: 80
    resourcePath: /health
    requestInterval: 30
    failureThreshold: 3
    enableSni: false
    cloudWatchAlarmConfiguration:
      alarmName: bridgeide-alb-health-failed
      alarmIdentifier: arn:aws:cloudwatch:us-west-2:<account-id>:alarm:bridgeide-alb-health
      insufficientDataHealthStatus: Unhealthy
```

**Cost Considerations:**
- Hosted Zone: $0.50/month
- Query charges: $0.40 per million queries (typical: 100M queries = $40/month)
- Health checks: $0.50/month per health check
- **Total Route 53:** ~$5-50/month depending on query volume

---

### 10. AWS Certificate Manager (ACM)

**What it does:** Issues and manages SSL/TLS certificates for HTTPS.

**Why it's relevant to BridgeIDE:**
- Secures HTTPS traffic to ALB
- Auto-renewal (no manual management)
- Supports wildcard certificates

#### Recommended Configuration

**Certificate Request:**

```yaml
certificate:
  domainName: bridgeide.example.com
  subjectAlternativeNames:
    - "*.bridgeide.example.com"
    - "api.bridgeide.example.com"
    - "cdn.bridgeide.example.com"
  validationMethod: DNS  # Recommended over EMAIL
  keyAlgorithm: RSA_2048  # or ECDSA_256 for better performance
  keyUsage:
    - DIGITAL_SIGNATURE
    - KEY_ENCIPHERMENT
  tags:
    - key: Application
      value: bridgeide
```

**DNS Validation:**

```yaml
# ACM automatically creates CNAME records in Route 53
# Example validation record:
validationRecords:
  - name: _12345abcdef.bridgeide.example.com
    type: CNAME
    value: _xyz789klmno.acm-validations.aws
```

**Cost Considerations:**
- ACM Public Certificates: Free
- ACM Private Certificates: $0.75/month per certificate + $0.01 per API call

---

### 11. Amazon CloudWatch

**What it does:** Centralized logging, metrics, and alarms for monitoring application health.

**Why it's relevant to BridgeIDE:**
- Collects logs from both EC2 instances via the CloudWatch agent
- Tracks custom metrics (API latency, business metrics)
- Triggers alarms for operational issues
- Enables distributed tracing via X-Ray

#### Recommended Configuration

**Log Groups:**

```yaml
logGroups:
  # Main EC2 Instance Service Logs (via CloudWatch agent)
  - name: /bridgeide/frontend
    retentionInDays: 30
    kmsKeyId: arn:aws:kms:us-west-2:<account-id>:key/<key-id>

  - name: /bridgeide/doorman
    retentionInDays: 30

  - name: /bridgeide/foundry
    retentionInDays: 30

  # Container Host EC2 Instance Logs
  - name: /bridgeide/racketeer
    retentionInDays: 30

  - name: /bridgeide/cerberus
    retentionInDays: 30

  - name: /bridgeide/dind
    retentionInDays: 14

  # Database Logs
  - name: /rds/aurora/bridgeide/postgresql
    retentionInDays: 30

  # ElastiCache Logs
  - name: /aws/elasticache/bridgeide/slow-log
    retentionInDays: 14

  - name: /aws/elasticache/bridgeide/engine-log
    retentionInDays: 14

  # VPC Flow Logs (for security troubleshooting)
  - name: /aws/vpc/flowlogs/bridgeide
    retentionInDays: 7

  # Application Performance Logs
  - name: /bridgeide/performance-metrics
    retentionInDays: 90
```

**Custom Metrics:**

```yaml
customMetrics:
  # API Performance
  - namespace: BridgeIDE/API
    metricName: RequestLatency
    unit: Milliseconds
    dimensions:
      - name: Service
        values: ["doorman", "foundry", "racketeer"]
      - name: Endpoint
        values: ["/health", "/api/*"]

  - namespace: BridgeIDE/API
    metricName: ErrorRate
    unit: Percent
    dimensions:
      - name: Service
      - name: StatusCode

  # Container Metrics
  - namespace: BridgeIDE/Containers
    metricName: ContainerUptime
    unit: Seconds
    dimensions:
      - name: ProjectId

  - namespace: BridgeIDE/Containers
    metricName: ActiveContainers
    unit: Count

  # Canvas API Metrics
  - namespace: BridgeIDE/CanvasAPI
    metricName: APICallDuration
    unit: Milliseconds
    dimensions:
      - name: Endpoint
      - name: Operation

  - namespace: BridgeIDE/CanvasAPI
    metricName: RateLimitHits
    unit: Count
```

**Dashboards:**

```yaml
dashboards:
  - name: BridgeIDE-Overview
    widgets:
      - type: Metric
        properties:
          metrics:
            - ["AWS/EC2", "CPUUtilization", { stat: Average }]
            - ["CWAgent", "mem_used_percent", { stat: Average }]
          period: 300
          yAxis:
            left:
              min: 0
              max: 100

      - type: Metric
        properties:
          metrics:
            - ["AWS/RDS", "CPUUtilization"]
            - ["AWS/RDS", "DatabaseConnections"]
            - ["AWS/RDS", "ReadLatency"]
          period: 60

      - type: Log
        properties:
          query: |
            fields @timestamp, @message
            | filter @message like /ERROR/
            | stats count() as ErrorCount by bin(5m)

  - name: BridgeIDE-Alarms
    widgets:
      # List of active alarms
      - type: MetricAlarm
        properties:
          alarmName: bridgeide-*
```

**Alarms:**

```yaml
alarms:
  # EC2 Instance Alarms
  - alarmName: bridgeide-main-ec2-high-cpu
    metricName: CPUUtilization
    namespace: AWS/EC2
    dimensions:
      - name: InstanceId
        value: i-main-app-instance-id
    statistic: Average
    period: 300
    evaluationPeriods: 2
    threshold: 80
    comparisonOperator: GreaterThanThreshold
    alarmActions:
      - arn:aws:sns:us-west-2:<account-id>:bridgeide-alerts

  - alarmName: bridgeide-container-host-high-cpu
    metricName: CPUUtilization
    namespace: AWS/EC2
    dimensions:
      - name: InstanceId
        value: i-container-host-instance-id
    statistic: Average
    threshold: 80
    comparisonOperator: GreaterThanThreshold

  - alarmName: bridgeide-container-host-disk-low
    metricName: disk_used_percent
    namespace: CWAgent
    dimensions:
      - name: InstanceId
        value: i-container-host-instance-id
      - name: path
        value: /
    threshold: 85
    comparisonOperator: GreaterThanThreshold

  # RDS Alarms
  - alarmName: bridgeide-rds-cpu-high
    metricName: CPUUtilization
    namespace: AWS/RDS
    dimensions:
      - name: DBInstanceIdentifier
        value: bridgeide-cluster
    threshold: 80
    comparisonOperator: GreaterThanThreshold

  - alarmName: bridgeide-rds-connection-high
    metricName: DatabaseConnections
    namespace: AWS/RDS
    threshold: 400
    comparisonOperator: GreaterThanThreshold

  - alarmName: bridgeide-rds-replication-lag
    metricName: AuroraBinlogReplicaLag
    namespace: AWS/RDS
    threshold: 1000  # 1 second in milliseconds
    comparisonOperator: GreaterThanThreshold

  # ElastiCache Alarms
  - alarmName: bridgeide-redis-cpu-high
    metricName: CPUUtilization
    namespace: AWS/ElastiCache
    threshold: 75
    comparisonOperator: GreaterThanThreshold

  - alarmName: bridgeide-redis-evictions
    metricName: Evictions
    namespace: AWS/ElastiCache
    threshold: 100
    comparisonOperator: GreaterThanThreshold

  # ALB Alarms
  - alarmName: bridgeide-alb-unhealthy-hosts
    metricName: UnHealthyHostCount
    namespace: AWS/ApplicationELB
    threshold: 0
    comparisonOperator: GreaterThanThreshold

  - alarmName: bridgeide-alb-target-response-time
    metricName: TargetResponseTime
    namespace: AWS/ApplicationELB
    threshold: 1  # 1 second
    comparisonOperator: GreaterThanThreshold

  # Application Alarms
  - alarmName: bridgeide-api-error-rate-high
    metricName: ErrorRate
    namespace: BridgeIDE/API
    threshold: 5  # 5% error rate
    comparisonOperator: GreaterThanThreshold

  - alarmName: bridgeide-canvas-rate-limit-exceeded
    metricName: RateLimitHits
    namespace: BridgeIDE/CanvasAPI
    threshold: 10
    comparisonOperator: GreaterThanThreshold
    treatMissingData: notBreaching
```

**Log Insights Queries:**

```sql
-- Find errors by service
fields @timestamp, @message, @logStream
| filter @message like /ERROR|Exception|Failed/
| stats count() as ErrorCount by @logStream
| sort ErrorCount desc

-- API latency percentiles by endpoint
fields @duration, @logStream
| filter @message like /API request/
| stats pct(@duration, 50), pct(@duration, 95), pct(@duration, 99) by @logStream

-- Canvas API call patterns
fields @timestamp, @message
| filter Service = "doorman" and @message like /Canvas API/
| stats count() as CallCount, avg(@duration) as AvgLatency by Operation
| sort CallCount desc

-- Container lifecycle events
fields @timestamp, containerId, @message
| filter @message like /container.*created|started|stopped/
| stats count() as Events by bin(5m)

-- Database query performance
fields @timestamp, query, duration
| filter duration > 1000  # Queries > 1 second
| stats count() as SlowQueries, avg(duration) as AvgDuration by query
| sort AvgDuration desc
```

**Cost Considerations:**
- Log ingestion: ~$0.50/GB
- Log storage: ~$0.03/GB/month
- CloudWatch Metrics: ~$0.30 per custom metric
- Alarms: Free for first 10, then $0.10 each
- **Total CloudWatch:** ~$20-50/month typical

---

### 12. AWS X-Ray (Distributed Tracing)

**What it does:** Traces requests across microservices to identify bottlenecks and failures.

**Why it's relevant to BridgeIDE:**
- Visualizes service-to-service dependencies
- Identifies latency in cross-service calls (e.g., Doorman → Canvas API)
- Helps debug complex multi-service interactions

#### Recommended Configuration

**X-Ray Sampling Rules:**

```yaml
samplingRules:
  - ruleName: HighVolume
    priority: 1000
    version: 2
    fixedRate: 0.01  # 1% of requests
    reservoirSize: 1  # Always trace at least 1 per second
    serviceName: "*"
    hostName: "*"
    HTTPMethod: "*"
    URLPath: "*"
    resourceARN: "*"

  - ruleName: CanvasAPI
    priority: 100
    version: 2
    fixedRate: 0.1  # 10% of Canvas API calls
    reservoirSize: 5
    serviceName: doorman
    httpMethod: POST
    urlPath: /api/canvas/*

  - ruleName: SlowRequests
    priority: 50
    version: 2
    fixedRate: 1.0  # Trace all requests > 1 second
    reservoirSize: 100
    serviceName: "*"
    responseStatus:
      fromStatus: 400
      toStatus: 599
```

**X-Ray Configuration on EC2:**

```bash
# Run X-Ray daemon as a Docker Compose sidecar on both EC2 instances
# Add to docker-compose.prod.yml:
#
#   xray-daemon:
#     image: public.ecr.aws/xray/aws-xray-daemon:latest
#     ports:
#       - "2000:2000/udp"
#     networks:
#       - infra-network
```

**Application Integration:**

```python
# Python example (Doorman service)
from aws_xray_sdk.core import xray_recorder
from aws_xray_sdk.core import patch_all

patch_all()

@app.route('/health')
@xray_recorder.capture('health_check')
def health():
    return {"status": "ok"}

@xray_recorder.capture('canvas_oauth_exchange')
def exchange_canvas_token(code):
    response = requests.post(
        f"{canvas_base_url}/api/v1/oauth_token",
        data={
            "client_id": canvas_client_id,
            "client_secret": canvas_client_secret,
            "code": code,
            "grant_type": "authorization_code"
        }
    )
    return response.json()
```

**Cost Considerations:**
- X-Ray pricing: ~$0.50 per million recorded calls
- Typical: 1M traces/month = $0.50/month
- **Total X-Ray:** ~$1-5/month

---

## Integration Patterns

### Service-to-Service Communication

```
┌─────────────────────────────────────────────────────────────┐
│                      Frontend (Next.js)                     │
│              - Authentication (via Doorman)                 │
│              - Project Management (via Foundry)             │
│              - Container Execution (via Racketeer)          │
└─────────────┬──────────────────────────────────────────────┘
              │
              ├─→ ALB (Internal service discovery)
              │
              ├─→ Doorman (Auth)
              │   ├─ PostgreSQL (user sessions)
              │   ├─ Canvas OAuth (external API)
              │   └─ JWT token issuance
              │
              ├─→ Foundry (Project Mgmt)
              │   ├─ PostgreSQL (project metadata)
              │   ├─ Docker Image Building (Docker socket)
              │   ├─ ECR (push images)
              │   └─ Racketeer (create containers)
              │
              ├─→ Racketeer (Container Execution)
              │   ├─ PostgreSQL (container state)
              │   ├─ Docker Engine (run containers)
              │   ├─ Cerberus (lifecycle coordination)
              │   └─ Project Containers (exec shells)
              │
              └─→ Cerberus (Lifecycle Mgmt)
                  ├─ Redis (state/coordination)
                  ├─ PostgreSQL (idle tracking)
                  ├─ Racketeer (stop containers)
                  └─ Canvas API (due date polling)
```

### Data Flow: Canvas Integration

```
┌─────────────────────┐
│  Canvas LMS         │ (External)
│  (Student data)     │
└──────────┬──────────┘
           │
           ├─ OAuth Token Exchange
           │
┌──────────▼──────────┐
│      Doorman        │
│  - Store canvas_id  │
│  - Store token      │
│  - JWT issuance     │
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│    PostgreSQL       │
│  - users table      │
│  - canvas_ids       │
│  - encrypted tokens │
└─────────────────────┘

┌─────────────────────┐
│      Cerberus       │
│  - Poll Canvas API  │
│  - Check due dates  │
│  - Trigger events   │
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│      Redis Pub/Sub  │
│  - Event stream     │
│  - Notify services  │
└─────────────────────┘
```

### Data Flow: Container Lifecycle

```
┌─────────────────────┐
│  User creates       │
│  project in IDE     │
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│      Foundry        │
│  - Create project   │
│  - Build image      │
│  - Push to ECR      │
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│   Docker Engine     │
│  - Build image      │
│  - Tag image        │
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│  Amazon ECR         │
│  - Store image      │
│  - Image scanning   │
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│    Racketeer        │
│  - Run container    │
│  - Allocate ports   │
│  - Store state      │
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│ Project Container   │
│  - Isolated IDE env │
│  - File operations  │
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│     Cerberus        │
│  - Monitor uptime   │
│  - Track idle time  │
│  - Stop when idle   │
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│      Redis          │
│  - Coordination     │
│  - Lifecycle events │
└─────────────────────┘
```

---

## Implementation Strategy

### Phase 1: Infrastructure Setup (Week 1-2)

1. **VPC Creation**
   - Create VPC with CIDR 10.0.0.0/16
   - Create public subnets (10.0.1.0/24, 10.0.2.0/24)
   - Create private subnets (10.0.11.0/24, 10.0.12.0/24)
   - Configure NAT gateway in public subnet AZ-A
   - Create security groups (ALB, `sg-main-app`, `sg-container-host`, RDS, ElastiCache)

2. **RDS Aurora PostgreSQL**
   - Create Aurora PostgreSQL cluster (Multi-AZ)
   - Configure automated backups (35-day retention)
   - Create database schemas
   - Enable CloudWatch monitoring

3. **ElastiCache Redis**
   - Create Redis replication group (Multi-AZ, automatic failover)
   - Enable persistence and keyspace event notifications
   - Set up authentication token

4. **Secrets Manager & Parameter Store**
   - Store all credentials (Canvas secret, JWT keys, DB password, Redis token)
   - Configure rotation policies
   - Store non-sensitive parameters

### Phase 2: EC2 & Container Setup (Week 2-3)

1. **ECR Repositories**
   - Create repositories for 5 services
   - Enable image scanning on push
   - Configure lifecycle policies

2. **Launch EC2 Instances**
   - Launch main instance (`t3.medium`) in private subnet AZ-A
   - Attach IAM instance role (ECR pull, Secrets Manager, CloudWatch, SSM)
   - Bootstrap Docker, Docker Compose, CloudWatch agent via user data
   - Launch container host instance (`t3.large`) in private subnet AZ-A
   - Attach IAM instance role with same permissions
   - Bootstrap Docker, Docker Compose, CloudWatch agent; configure DinD

3. **CI/CD Pipeline** (GitHub Actions)
   ```yaml
   # Example GitHub Actions workflow
   name: Deploy to EC2
   on:
     push:
       branches: [main]
   jobs:
     deploy:
       runs-on: ubuntu-latest
       steps:
         - uses: actions/checkout@v3
         - name: Configure AWS credentials
           uses: aws-actions/configure-aws-credentials@v2
         - name: Login to ECR
           run: aws ecr get-login-password --region us-west-2 | docker login --username AWS --password-stdin $ECR_REGISTRY
         - name: Build and push images
           run: |
             for service in frontend doorman foundry racketeer cerberus; do
               docker build -t $ECR_REGISTRY/bridgeide-$service:$GITHUB_SHA $service/
               docker push $ECR_REGISTRY/bridgeide-$service:$GITHUB_SHA
             done
         - name: Deploy to EC2 via SSM
           run: |
             aws ssm send-command \
               --instance-ids i-main-app-instance-id \
               --document-name AWS-RunShellScript \
               --parameters commands=["cd /opt/bridgeide && docker compose pull && docker compose up -d"]
   ```

### Phase 3: Load Balancer & DNS (Week 3)

1. **ALB Configuration**
   - Create Application Load Balancer
   - Create target groups for each service
   - Configure path-based routing rules
   - Enable access logs to S3

2. **ACM Certificate**
   - Request SSL certificate for `bridgeide.example.com`
   - Configure DNS validation in Route 53

3. **Route 53 DNS**
   - Create hosted zone
   - Add A record for main domain
   - Add CNAME records for subdomains
   - Configure health checks

### Phase 4: Monitoring & Optimization (Week 4)

1. **CloudWatch Setup**
   - Create log groups for all services
   - Configure log retention policies
   - Create custom metrics
   - Set up alarms

2. **X-Ray Configuration**
   - Deploy X-Ray daemon as sidecar
   - Instrument application code
   - Configure sampling rules

3. **Performance Testing**
   - Load test with expected peak load
   - Measure latency and throughput
   - Identify bottlenecks
   - Optimize configurations

### Phase 5: Security Hardening (Ongoing)

1. **IAM Least Privilege**
   - Create specific roles for each service
   - Restrict S3 access by bucket and prefix
   - Limit RDS access to specific databases

2. **Network Security**
   - Implement network ACLs
   - Enable VPC Flow Logs
   - Review security group rules

3. **Encryption**
   - Enable encryption at rest (RDS, ElastiCache, S3)
   - Enable encryption in transit (KMS)
   - Use ACM certificates for HTTPS

---

## Cost Estimation

### Monthly Cost Breakdown (Production Environment)

| Service | Instance/Config | Quantity | Unit Cost | Monthly Cost |
|---------|---|---|---|---|
| **EC2 Main Instance** | t3.medium | 1 | $30/mo | $30 |
| **EC2 Container Host** | t3.large | 1 | $60/mo | $60 |
| **EBS Storage** | gp3 | 130 GB total | $0.08/GB | $10 |
| **RDS Aurora** | db.t4g.small | 2 instances (Multi-AZ) | $80/instance | $160 |
| **RDS Storage** | 10-50 GB | 30 GB avg | $0.20/GB | $6 |
| **ElastiCache** | cache.r6g.large | 2 nodes (Multi-AZ) | $57/node | $114 |
| **ALB** | Standard | 1 | $16/month | $16 |
| **ALB LCU** | Load capacity | ~5 LCU | $0.006/LCU | $30 |
| **ECR Storage** | Repository | 5 repos | $0.10/GB | $3 |
| **S3 Data** | Submissions/exports | 100 GB | $0.023/GB | $2.30 |
| **S3 Requests** | PUT/GET | 1M req/mo | $0.005/1k | $5 |
| **CloudFront** | Static assets | 1 GB/mo | $0.085/GB | $10 |
| **Route 53** | Hosted zone | 1 | $0.50/mo | $0.50 |
| **Route 53 Queries** | DNS queries | 50M/mo | $0.40/M | $20 |
| **CloudWatch Logs** | Ingestion | 5 GB/mo | $0.50/GB | $2.50 |
| **CloudWatch Metrics** | Custom metrics | 20 metrics | $0.30/metric | $6 |
| **Secrets Manager** | Secrets | 6 secrets | $0.40/mo | $2.40 |
| **ACM Certificate** | Public cert | 1 | Free | $0 |
| **NAT Gateway** | Per AZ | 1 | $32/mo | $32 |
| **Data Transfer** | Out of AWS | 10 GB/mo | $0.09/GB | $0.90 |
| | | | **TOTAL** | **~$510/month** |

### Cost Optimization Strategies

1. **Reserved Instances** (save 30-40%)
   - Reserve EC2 instances for 1 year: -$25/month
   - Reserve RDS instances for 1 year: -$50/month
   - Reserve ElastiCache nodes for 1 year: -$40/month
   - **Annual savings: ~$1,380**

2. **Right-sizing**
   - Monitor actual EC2 CPU and memory usage
   - Scale down RDS to `db.t4g.micro` during off-season
   - Stop or snapshot non-production instances between semesters

3. **S3 Lifecycle**
   - Move old submissions to Glacier after 90 days (save 75%)
   - Set 7-year expiration per FERPA

4. **Log Retention**
   - Reduce CloudWatch retention from 30 to 7 days for non-critical logs
   - Save ~$10/month

### Cost with Optimizations
- **Production baseline:** ~$510/month
- **With 1-year reservations:** ~$395/month
- **Off-season (stopped/downsized instances):** ~$200/month
- **Annual estimated cost:** $3,500-5,500

---

## Security & Compliance

### FERPA Compliance

BridgeIDE handles student educational records and must comply with FERPA (Family Educational Rights and Privacy Act):

1. **Data Encryption**
   - Enable encryption at rest for RDS, ElastiCache, S3
   - Enable encryption in transit (TLS 1.2+)
   - Use KMS customer-managed keys

2. **Access Control**
   - Implement row-level security in PostgreSQL
   - Use IAM roles for service-to-service access
   - Audit all data access with CloudTrail

3. **Data Retention**
   - RDS automated backups: 35 days
   - S3 object versions: 2,555 days (7 years)
   - CloudWatch Logs: 30 days
   - Access logs: 90 days

4. **Audit Logging**
   - Enable CloudTrail for all API calls
   - Enable VPC Flow Logs for network monitoring
   - Enable RDS audit logging
   - Enable S3 access logging

### Least-Privilege IAM

**Doorman Task Role:**
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "secretsmanager:GetSecretValue"
      ],
      "Resource": [
        "arn:aws:secretsmanager:us-west-2:<account-id>:secret:/bridgeide/canvas-*",
        "arn:aws:secretsmanager:us-west-2:<account-id>:secret:/bridgeide/jwt-*"
      ]
    },
    {
      "Effect": "Allow",
      "Action": [
        "ssm:GetParameter"
      ],
      "Resource": [
        "arn:aws:ssm:us-west-2:<account-id>:parameter/bridgeide/*"
      ]
    },
    {
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": "arn:aws:logs:us-west-2:<account-id>:log-group:/bridgeide/*"
    }
  ]
}
```

### Network Security

1. **Security Groups**
   - ALB: Accept only 80/443 from 0.0.0.0/0
   - Main EC2 (`sg-main-app`): Accept only from ALB on service ports
   - Container Host (`sg-container-host`): Accept only from ALB (Racketeer) and main EC2 (internal calls)
   - RDS: Accept only from `sg-main-app` and `sg-container-host`
   - ElastiCache: Accept only from `sg-main-app` and `sg-container-host`

2. **VPC Endpoints**
   - S3 Gateway endpoint (no internet exposure for S3 traffic)
   - Secrets Manager interface endpoint (keeps credential fetching off the public internet)
   - SSM interface endpoint (enables SSM Session Manager without internet access)

3. **WAF (Optional)**
   - Enable AWS WAF on ALB
   - Block known malicious patterns
   - Rate limit by IP address

### Secrets Rotation

```yaml
rotationFunctions:
  # Automatic Canvas secret rotation
  - name: rotate-canvas-secret
    runtime: python3.11
    timeout: 60
    handler: rotate.lambda_handler
    environment:
      SECRETS_MANAGER_ENDPOINT: https://secretsmanager.us-west-2.amazonaws.com
    code: |
      def lambda_handler(event, context):
          secret_id = event['SecretId']
          client_request_token = event['ClientRequestToken']

          # Fetch current secret
          sm = boto3.client('secretsmanager')
          response = sm.get_secret_value(SecretId=secret_id)
          current_secret = json.loads(response['SecretString'])

          # Request new Canvas client secret (manual step for now)
          # In production, you'd call Canvas API to rotate
          new_secret = current_secret.copy()
          new_secret['rotatedAt'] = datetime.now().isoformat()

          # Update secret
          sm.put_secret_value(
              SecretId=secret_id,
              ClientRequestToken=client_request_token,
              SecretString=json.dumps(new_secret),
              VersionStages=['AWSPENDING']
          )

          # Finalize rotation
          sm.update_secret_version_stage(
              SecretId=secret_id,
              VersionStage='AWSCURRENT',
              MoveToVersionId=client_request_token,
              RemoveFromVersionId=response['VersionId']
          )
```

---

## Monitoring & Observability

### Key Performance Indicators (KPIs)

| KPI | Target | Alert Threshold |
|-----|--------|-----------------|
| **API Latency (p95)** | < 500ms | > 1000ms |
| **Error Rate** | < 1% | > 5% |
| **Container Uptime** | > 99.5% | < 99% |
| **Database Connection Pool** | < 70% | > 80% |
| **Cache Hit Rate** | > 80% | < 70% |
| **Canvas API Latency** | < 2000ms | > 3000ms |
| **RDS CPU Utilization** | < 60% | > 80% |
| **Memory Utilization** | < 70% | > 85% |

### Alerting Strategy

```yaml
alertChannels:
  - name: critical
    sns: arn:aws:sns:us-west-2:<account-id>:bridgeide-critical-alerts
    recipients:
      - oncall@bridgeide.example.com
    escalation: page
    responseTime: 15 minutes

  - name: warning
    sns: arn:aws:sns:us-west-2:<account-id>:bridgeide-warnings
    recipients:
      - engineering@bridgeide.example.com
    responseTime: 1 hour

  - name: info
    slack: #bridgeide-monitoring
    responseTime: 4 hours
```

### Example Runbooks

**Alert: High API Error Rate**
```markdown
## Error Rate > 5%

1. Check CloudWatch Logs for errors
   - Filter by @message like /ERROR|Exception/
   - Identify affected service and endpoint

2. Check metrics
   - EC2 CPU/Memory utilization
   - RDS connection count
   - ElastiCache evictions

3. Investigate recent deployments
   - Did error rate spike after deployment?
   - Rollback if necessary

4. Check Canvas API status
   - Rate limiting?
   - Authentication issues?

5. Escalate if unresolved after 15 minutes
```

---

## Disaster Recovery & Backup

### Backup Strategy

| Component | Backup Method | Retention | RPO | RTO |
|-----------|---|---|---|---|
| **PostgreSQL** | Automated RDS snapshots | 35 days | <1 sec | 5 min |
| **PostgreSQL** | Manual backups | 1 year | Manual | 10 min |
| **Redis** | RDB snapshots | 5 days | <1 min | 2 min |
| **S3 Data** | Versioning | Unlimited | <1 min | 5 min |
| **ECR Images** | Image tags + replicas | Unlimited | <1 min | 2 min |
| **Configuration** | IaC (Terraform) | Git history | Manual | 15 min |

### Recovery Procedures

**Database Recovery (RDS)**
```bash
# Restore from automated backup to point-in-time
aws rds restore-db-cluster-to-point-in-time \
  --db-cluster-identifier bridgeide-cluster-restored \
  --source-db-cluster-identifier bridgeide-cluster \
  --restore-type copy-on-write \
  --restore-to-time 2026-03-06T12:30:00Z

# Update DATABASE_URL in Secrets Manager/Parameter Store to point to restored DB, then restart services via SSM
# Verify data integrity
# Promote restored cluster as primary (if needed)
```

**Redis Recovery**
```bash
# ElastiCache automatic failover for replica promotion
# Manual recovery from snapshot:
aws elasticache create-cache-cluster \
  --cache-cluster-id bridgeide-redis-restored \
  --engine redis \
  --snapshot-name bridgeide-redis-backup-2026-03-06
```

**Application Recovery**
```bash
# Rollback to a previous image tag on the main EC2 instance via SSM
aws ssm send-command \
  --instance-ids i-main-app-instance-id \
  --document-name AWS-RunShellScript \
  --parameters commands=["cd /opt/bridgeide && IMAGE_TAG=v1.2.3 docker compose up -d"]

# Restart all services without pulling new images
aws ssm send-command \
  --instance-ids i-main-app-instance-id \
  --document-name AWS-RunShellScript \
  --parameters commands=["cd /opt/bridgeide && docker compose restart"]
```

---

## Migration Path from Docker Compose

### Step-by-Step Migration

**Step 1: Baseline Performance Metrics**
- Measure current Docker Compose performance
- Document response times, throughput, resource usage
- Establish baseline for comparison

**Step 2: Infrastructure Build-out**
- Follow Phase 1-4 from Implementation Strategy
- Create all AWS resources in parallel
- Do NOT migrate traffic yet

**Step 3: Data Migration**
```bash
# Export PostgreSQL from Docker Compose
docker-compose exec db pg_dump -U bridgeide -d bridgeide > backup.sql

# Import to RDS Aurora
aws rds-db auth token --hostname <rds-endpoint> --port 5432 --region us-west-2 --username bridgeide | \
  PGPASSWORD=$(cat /dev/stdin) psql -h <rds-endpoint> -U bridgeide < backup.sql

# Verify data integrity
SELECT COUNT(*) FROM users;
SELECT COUNT(*) FROM projects;
SELECT COUNT(*) FROM submissions;
```

**Step 4: Image Migration**
```bash
# Build and push Docker images from source to ECR
aws ecr get-login-password --region $AWS_REGION | \
  docker login --username AWS --password-stdin $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com

for service in frontend doorman foundry racketeer cerberus; do
  docker build -t $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/bridgeide-$service:v1.0 \
    -f $service/Dockerfile $service/
  docker push $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/bridgeide-$service:v1.0
done
```

**Step 5: Parallel Running (Shadow Mode)**
- Launch EC2 instances and start services via SSM Run Command
- Route test traffic to the new EC2-based ALB
- Compare responses against existing Docker Compose environment
- Monitor for inconsistencies

**Step 6: Cutover**
```bash
# Update DNS to point to EC2 ALB
aws route53 change-resource-record-sets \
  --hosted-zone-id Z1234567890ABC \
  --change-batch '{
    "Changes": [{
      "Action": "UPSERT",
      "ResourceRecordSet": {
        "Name": "bridgeide.example.com",
        "Type": "A",
        "AliasTarget": {
          "HostedZoneId": "Z35SXDOTRQ7X7K",
          "DNSName": "bridgeide-alb-123456789.us-west-2.elb.amazonaws.com",
          "EvaluateTargetHealth": true
        }
      }
    }]
  }'

# Verify traffic shift
watch -n 5 'curl -s https://bridgeide.example.com/health'

# Monitor error rates and latency
```

**Step 7: Validation**
- Health checks passing for all services
- API response times within 5% of baseline
- Error rate < 1%
- All Canvas integration flows working
- WebSocket connections stable

**Step 8: Decommission Docker Compose**
```bash
# Keep Docker Compose running for 48 hours as rollback
# Monitor for issues
# If all is well, tear down
docker-compose down -v
```

---

## Open Questions & Next Steps

### Architectural Decisions Needed

1. **Project Containers Isolation**
   - Current local architecture uses `sandbox-network` for student project containers
   - On the container host, the DinD daemon manages this network internally
   - **Verify:** Confirm that DinD-managed sandbox containers cannot reach the host daemon or RDS/ElastiCache directly; apply Docker network policies within DinD

2. **Real-time Features (WebSocket)**
   - ALB supports WebSocket, but sticky sessions pin a user to one instance
   - With a single container host, this is not a problem now; revisit if multiple container hosts are added
   - **Current solution:** ALB sticky sessions (24-hour lb_cookie) on Racketeer target group

3. **Canvas API Rate Limiting**
   - Canvas has strict rate limits (~1000 requests/hour per token)
   - Doorman and Cerberus both call Canvas API
   - **Solution:** Implement request queue + exponential backoff in Doorman; centralize Canvas API calls where possible

4. **EC2 Instance Updates / Deployments**
   - Deployments via SSM Run Command restart Docker Compose services
   - Brief downtime during `docker compose up -d` if images are pulled during restart
   - **Mitigation:** Pre-pull images before restarting; consider blue/green EC2 swaps via ALB target group deregistration for zero-downtime

### Infrastructure Validation Checklist

- [ ] VPC created with public/private subnets across 2 AZs
- [ ] Security groups configured with least-privilege rules (`sg-alb`, `sg-main-app`, `sg-container-host`, `sg-rds-postgres`, `sg-elasticache-redis`)
- [ ] RDS Aurora PostgreSQL cluster deployed, Multi-AZ enabled, and tested
- [ ] ElastiCache Redis replication group deployed with automatic failover and tested
- [ ] ECR repositories created with image scanning enabled for all 5 services
- [ ] Main EC2 instance launched with IAM role, Docker, Docker Compose, and CloudWatch agent
- [ ] Container host EC2 instance launched with DinD sidecar running and verified
- [ ] Racketeer/Cerberus confirmed connecting to DinD via `DOCKER_HOST=tcp://dind:2375`
- [ ] ALB configured with path-based routing and health checks for all 4 target groups
- [ ] ACM certificate requested and DNS-validated
- [ ] Route 53 DNS records created and validated
- [ ] Secrets Manager populated with all credentials
- [ ] CloudWatch agent configured on both EC2 instances and shipping logs
- [ ] CloudWatch log groups created with retention policies
- [ ] Alarms configured for EC2 CPU, disk, RDS, ElastiCache, and ALB metrics
- [ ] IAM instance roles created with least-privilege policies
- [ ] SSM Session Manager access confirmed (no direct SSH needed)
- [ ] Load test performed with expected peak concurrent student load
- [ ] Disaster recovery procedures tested (RDS PITR restore, Redis failover)
- [ ] FERPA compliance verified (encryption at rest and in transit)

### Future Enhancements

1. **Zero-Downtime Deployments**
   - Pre-pull Docker images on EC2 before restarting services
   - Blue/green swap via ALB target group deregistration/registration
   - Add a second main EC2 instance behind the ALB for rolling deploys

2. **Auto Scaling (Container Host)**
   - Add a second container host EC2 instance if concurrent sandbox load exceeds single-instance capacity
   - Use ALB Racketeer target group to spread load across hosts
   - Redis pub/sub already supports multi-host container coordination

3. **Observability Improvements**
   - Instrument Python services with AWS X-Ray SDK for distributed tracing
   - Add structured JSON logging for easier CloudWatch Insights queries
   - Build a CloudWatch dashboard for container host disk and DinD activity

4. **Multi-Region Deployment**
   - Cross-region RDS read replica for disaster recovery
   - Route 53 health-check routing between regions if geographic redundancy is needed

---

## Recommended AWS Deployment Architecture Diagram

```mermaid
graph TB
    subgraph "Internet"
        Users["Users"]
        CanvasLMS["Canvas LMS API"]
    end

    subgraph "AWS Route 53"
        DNS["DNS: bridgeide.example.com"]
    end

    subgraph "AWS VPC: 10.0.0.0/16"
        subgraph "Public Subnets (AZ-A, AZ-B)"
            IGW["Internet Gateway"]
            NAT["NAT Gateway (AZ-A)"]
            ALB["Application Load Balancer<br/>HTTPS, Path-based Routing, ACM TLS"]
        end

        subgraph "Private Subnet AZ-A"
            subgraph "Main EC2 Instance"
                FE["Frontend (Next.js) :3000"]
                DM["Doorman (Auth) :3334"]
                FD["Foundry (Projects) :3335"]
            end

            subgraph "Container Host EC2 Instance"
                RK["Racketeer (Container Exec) :3333"]
                CB["Cerberus (Lifecycle) :3336"]
                DinD["DinD Daemon :2375"]
                Sandboxes["Student Sandbox Containers"]
            end

            subgraph "Managed Data Layer"
                RDS["RDS Aurora PostgreSQL<br/>Primary (AZ-A) + Standby (AZ-B)"]
                Redis["ElastiCache Redis<br/>Primary (AZ-A) + Replica (AZ-B)"]
            end
        end
    end

    subgraph "AWS Services"
        ECR["ECR - Container Registry"]
        S3["S3 - Submissions, Exports, ALB Logs"]
        Secrets["Secrets Manager + Parameter Store"]
        CW["CloudWatch Logs, Metrics, Alarms"]
    end

    Users -->|HTTPS| DNS
    DNS --> ALB
    IGW --> NAT

    ALB -->|"Path: /"| FE
    ALB -->|"Path: /api/doorman"| DM
    ALB -->|"Path: /api/foundry"| FD
    ALB -->|"Path: /api/racketeer"| RK

    DM -->|OAuth| CanvasLMS
    CB -->|Poll due dates| CanvasLMS

    RK -->|Docker SDK| DinD
    CB -->|Docker SDK| DinD
    DinD -->|manages| Sandboxes

    FE --> RDS
    DM --> RDS
    FD --> RDS
    RK --> RDS
    CB --> RDS

    CB -->|Keyspace events + pub/sub| Redis
    RK -->|State| Redis
    DM -->|Session state| Redis

    FD -->|Push images| ECR
    RK -->|Pull images| ECR

    RK -->|Export| S3
    ALB -->|Access logs| S3

    FE -->|Logs + Metrics| CW
    DM -->|Logs + Metrics| CW
    FD -->|Logs + Metrics| CW
    RK -->|Logs + Metrics| CW
    CB -->|Logs + Metrics| CW
    RDS -->|Metrics| CW
    Redis -->|Metrics| CW

    DM -->|Fetch secrets| Secrets
    FD -->|Fetch secrets| Secrets
    CB -->|Fetch secrets| Secrets
    RK -->|Fetch secrets| Secrets
```

---

## Quick Reference

### AWS Service Endpoints (us-west-2 region)

| Service | Endpoint | Port |
|---------|----------|------|
| RDS Aurora | `bridgeide-cluster.c9akciq32.us-west-2.rds.amazonaws.com` | 5432 |
| ElastiCache | `bridgeide-redis.abc123.ng.0001.usw2.cache.amazonaws.com` | 6379 |
| ECR | `<account-id>.dkr.ecr.us-west-2.amazonaws.com` | 443 |
| ALB | `bridgeide-alb-123456789.us-west-2.elb.amazonaws.com` | 80/443 |
| CloudWatch | `monitoring.us-west-2.amazonaws.com` | 443 |
| Secrets Manager | `secretsmanager.us-west-2.amazonaws.com` | 443 |
| Parameter Store | `ssm.us-west-2.amazonaws.com` | 443 |

### Common AWS CLI Commands

```bash
# Deploy to main EC2 instance via SSM (no SSH needed)
aws ssm send-command \
  --instance-ids i-main-app-instance-id \
  --document-name AWS-RunShellScript \
  --parameters commands=["cd /opt/bridgeide && docker compose pull && docker compose up -d"]

# Deploy to container host EC2 instance via SSM
aws ssm send-command \
  --instance-ids i-container-host-instance-id \
  --document-name AWS-RunShellScript \
  --parameters commands=["cd /opt/bridgeide && docker compose pull && docker compose up -d"]

# Open interactive SSM session on an instance
aws ssm start-session --target i-main-app-instance-id

# Check RDS cluster status
aws rds describe-db-clusters --db-cluster-identifier bridgeide-cluster

# Get ElastiCache replication group info
aws elasticache describe-replication-groups --replication-group-id bridgeide-redis

# Retrieve secret from Secrets Manager
aws secretsmanager get-secret-value --secret-id /bridgeide/canvas-client-secret

# View CloudWatch Logs (service logs shipped by CloudWatch agent)
aws logs tail /bridgeide/doorman --follow
aws logs tail /bridgeide/racketeer --follow

# Create RDS snapshot
aws rds create-db-cluster-snapshot \
  --db-cluster-identifier bridgeide-cluster \
  --db-cluster-snapshot-identifier bridgeide-cluster-snap-$(date +%Y%m%d-%H%M%S)

# Check ALB target health
aws elbv2 describe-target-health \
  --target-group-arn arn:aws:elasticloadbalancing:us-west-2:<account-id>:targetgroup/bridgeide-frontend/abc123def456

# Push a new image to ECR
aws ecr get-login-password --region us-west-2 | \
  docker login --username AWS --password-stdin <account-id>.dkr.ecr.us-west-2.amazonaws.com
docker build -t bridgeide-doorman:latest doorman/
docker tag bridgeide-doorman:latest <account-id>.dkr.ecr.us-west-2.amazonaws.com/bridgeide-doorman:latest
docker push <account-id>.dkr.ecr.us-west-2.amazonaws.com/bridgeide-doorman:latest
```

### Environment Variables for EC2 Services

```bash
# Doorman Service
DOORMAN_PORT=3334
DOORMAN_HOST=0.0.0.0
DOORMAN_JWT_ALGORITHM=HS256
DOORMAN_JWT_EXPIRY_HOURS=24
DATABASE_URL=postgresql://bridgeide:${DB_PASSWORD}@bridgeide-cluster.c9akciq32.us-west-2.rds.amazonaws.com:5432/bridgeide
CANVAS_BASE_URL=https://bridge-canvas.duckdns.org
CANVAS_CLIENT_ID=10000000000003

# Foundry Service
FOUNDRY_PORT=3335
FOUNDRY_HOST=0.0.0.0
DATABASE_URL=postgresql://bridgeide:${DB_PASSWORD}@bridgeide-cluster.c9akciq32.us-west-2.rds.amazonaws.com:5432/bridgeide
DOORMAN_URL=http://doorman:3334
RACKETEER_URL=http://racketeer:3333
FOUNDRY_PROJECTS_PATH=/app/projects

# Racketeer / Cerberus (container host instance)
DOCKER_HOST=tcp://dind:2375   # Connect to DinD, not host socket
FOUNDRY_ENVIRONMENTS_PATH=/app/environments

# Racketeer Service
RACKETEER_PORT=3333
RACKETEER_HOST=0.0.0.0
DOORMAN_URL=http://doorman:3334
FOUNDRY_URL=http://foundry:3335
CERBERUS_URL=http://cerberus:3336

# Cerberus Service
REDIS_URL=redis://bridgeide-redis.abc123.ng.0001.usw2.cache.amazonaws.com:6379
DATABASE_URL=postgresql://bridgeide:${DB_PASSWORD}@bridgeide-cluster.c9akciq32.us-west-2.rds.amazonaws.com:5432/bridgeide
CANVAS_BASE_URL=https://bridge-canvas.duckdns.org
IDLE_TIMEOUT_SECONDS=600
DUE_DATE_POLL_INTERVAL_SECONDS=300

# Frontend Service
NODE_ENV=production
NEXT_TELEMETRY_DISABLED=1
NEXT_PUBLIC_RACKETEER_URL=https://bridgeide.example.com/api/racketeer
NEXT_PUBLIC_DOORMAN_URL=https://bridgeide.example.com/api/doorman
NEXT_PUBLIC_FOUNDRY_URL=https://bridgeide.example.com/api/foundry
```

### Useful Documentation Links

- [AWS EC2 User Guide](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/)
- [RDS Aurora User Guide](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraMySQLReleaseNotes/)
- [ElastiCache Redis Documentation](https://docs.aws.amazon.com/elasticache/latest/red-ug/)
- [Application Load Balancer User Guide](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/)
- [VPC User Guide](https://docs.aws.amazon.com/vpc/latest/userguide/)
- [IAM Best Practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)
- [CloudWatch User Guide](https://docs.aws.amazon.com/cloudwatch/)
- [AWS X-Ray Developer Guide](https://docs.aws.amazon.com/xray/latest/devguide/)

---

## Document Maintenance

**Version History:**
- v1.0 (March 2026): Initial production-ready architecture document

**Review Schedule:** Quarterly (every 3 months)

**Last Reviewed:** March 6, 2026

**Next Review:** June 6, 2026

**Maintained By:** Cloud Infrastructure Team

**Feedback:** Submit issues or suggestions via team channel

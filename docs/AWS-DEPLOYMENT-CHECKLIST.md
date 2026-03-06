# BridgeIDE AWS Deployment Checklist

Use this checklist to track your AWS infrastructure deployment progress. Cross off items as they are completed.

## Pre-Deployment Planning

- [ ] AWS Account created and root account secured
- [ ] Billing alerts configured in AWS Billing console
- [ ] AWS region selected: **us-west-2** (update as needed)
- [ ] Domain name secured: **bridgeide.example.com** (update as needed)
- [ ] Canvas LMS sandbox environment confirmed with credentials
- [ ] Security & compliance requirements reviewed (FERPA, SOC2, etc.)
- [ ] Team access permissions defined (IAM users/roles)
- [ ] Disaster recovery RTO/RPO requirements confirmed

## Phase 1: Network Infrastructure (Week 1)

### VPC & Subnets
- [ ] Create VPC: `bridgeide-vpc` (10.0.0.0/16)
- [ ] Create Internet Gateway: `bridgeide-igw`
- [ ] Create Public Subnets:
  - [ ] `bridgeide-public-subnet-a` (10.0.1.0/24, AZ-A)
  - [ ] `bridgeide-public-subnet-b` (10.0.2.0/24, AZ-B)
- [ ] Create Private Subnets:
  - [ ] `bridgeide-private-subnet-a` (10.0.11.0/24, AZ-A)
  - [ ] `bridgeide-private-subnet-b` (10.0.12.0/24, AZ-B)
- [ ] Create NAT Gateways:
  - [ ] Allocate Elastic IP for NAT Gateway A
  - [ ] Create NAT Gateway A in public subnet A
  - [ ] Allocate Elastic IP for NAT Gateway B
  - [ ] Create NAT Gateway B in public subnet B
- [ ] Create Route Tables:
  - [ ] Public route table: 0.0.0.0/0 → IGW
  - [ ] Private route table: 0.0.0.0/0 → NAT Gateway
  - [ ] Associate public subnets with public RT
  - [ ] Associate private subnets with private RT

### Security Groups
- [ ] ALB Security Group:
  - [ ] Inbound: 80 (HTTP) from 0.0.0.0/0
  - [ ] Inbound: 443 (HTTPS) from 0.0.0.0/0
  - [ ] Outbound: All traffic
- [ ] ECS Tasks Security Group:
  - [ ] Inbound: 3000, 3333-3336 from ALB-SG
  - [ ] Inbound: 3000-3336 from self (service-to-service)
  - [ ] Outbound: All traffic (for Canvas API, npm packages)
- [ ] RDS Security Group:
  - [ ] Inbound: 5432 (PostgreSQL) from ECS-SG
  - [ ] Outbound: None required
- [ ] ElastiCache Security Group:
  - [ ] Inbound: 6379 (Redis) from ECS-SG
  - [ ] Outbound: None required

## Phase 2: Data Layer (Week 1-2)

### RDS Aurora PostgreSQL
- [ ] Create DB Subnet Group: `bridgeide-db-subnet-group`
- [ ] Create Aurora Cluster: `bridgeide-cluster`
  - [ ] Engine: Aurora PostgreSQL 16
  - [ ] Instance class: `db.t4g.small`
  - [ ] Multi-AZ: **Enabled**
  - [ ] Storage encryption: **Enabled** (with custom KMS key)
  - [ ] Backup retention: 35 days
  - [ ] Backup window: 03:00-04:00 UTC
  - [ ] Maintenance window: sun:04:00-sun:05:00 UTC
- [ ] Create RDS Parameter Group: `bridgeide-postgres-params`
  - [ ] Configure slow query logging
  - [ ] Configure log_statement
  - [ ] Enable logical replication
- [ ] Create RDS Cluster Parameter Group for Aurora-specific settings
- [ ] Enable CloudWatch Enhanced Monitoring (60s interval)
- [ ] Create initial database and schema
  - [ ] Run `db/init.sql` (or equivalent)
  - [ ] Create schemas: users, projects, submissions, canvas_integrations
- [ ] Test database connectivity from ECS security group

### ElastiCache Redis
- [ ] Create Cache Subnet Group: `bridgeide-cache-subnet-group`
- [ ] Create Redis Cluster: `bridgeide-redis`
  - [ ] Engine: Redis 7.x
  - [ ] Node type: `cache.r6g.large`
  - [ ] Number of shards: 3 (cluster mode enabled)
  - [ ] Replicas per shard: 1
  - [ ] Automatic failover: **Enabled**
  - [ ] Multi-AZ: **Enabled**
  - [ ] Encryption at rest: **Enabled**
  - [ ] Encryption in transit: **Enabled**
  - [ ] Auth token: Generated (16+ character random string)
- [ ] Create Parameter Group: `bridgeide-redis-params`
  - [ ] `notify-keyspace-events = Ex`
  - [ ] `maxmemory-policy = allkeys-lru`
  - [ ] `appendonly = yes`
- [ ] Enable CloudWatch Logs:
  - [ ] Slow log
  - [ ] Engine log
- [ ] Test Redis connectivity from ECS security group

## Phase 3: Secrets & Configuration (Week 2)

### AWS Secrets Manager
- [ ] Create secret: `/bridgeide/canvas-client-secret`
  - [ ] Include: clientId, clientSecret, baseUrl, redirectUri
  - [ ] Set rotation: 365 days
- [ ] Create secret: `/bridgeide/jwt-keys`
  - [ ] Include: signingKey, encryptionKey, algorithm
  - [ ] Set rotation: 90 days
- [ ] Create secret: `/bridgeide/doorman-secret-key`
  - [ ] Set rotation: 180 days
- [ ] Create secret: `/bridgeide/cerberus-internal-token`
  - [ ] Set rotation: 90 days
- [ ] Create secret: `/bridgeide/redis-auth-token`
  - [ ] Set rotation: 180 days
- [ ] Create secret: `/bridgeide/rds-master-password`
  - [ ] Enable automatic RDS rotation
  - [ ] Rotation interval: 90 days

### AWS Systems Manager Parameter Store
- [ ] Create parameter: `/bridgeide/racketeer-url` = `http://racketeer:3333`
- [ ] Create parameter: `/bridgeide/doorman-url` = `http://doorman:3334`
- [ ] Create parameter: `/bridgeide/foundry-url` = `http://foundry:3335`
- [ ] Create parameter: `/bridgeide/cerberus-url` = `http://cerberus:3336`
- [ ] Create parameter: `/bridgeide/canvas-base-url` = `https://bridge-canvas.duckdns.org`
- [ ] Create parameter: `/bridgeide/canvas-api-version` = `v1`
- [ ] Create parameter: `/bridgeide/idle-timeout-seconds` = `600`
- [ ] Create parameter: `/bridgeide/due-date-poll-interval-seconds` = `300`
- [ ] Create feature flag parameters:
  - [ ] `/bridgeide/feature-canvas-integration` = `true`
  - [ ] `/bridgeide/feature-real-time-collaboration` = `true`

### KMS Keys
- [ ] Create KMS key: `bridgeide-master-key`
  - [ ] Enable key rotation
  - [ ] Set key policy for Secrets Manager access
  - [ ] Set key policy for RDS access
  - [ ] Set key policy for S3 access

## Phase 4: Container Infrastructure (Week 2-3)

### ECR Repositories
- [ ] Create repository: `bridgeide-frontend`
  - [ ] Enable image scan on push
  - [ ] Enable lifecycle policy (keep 10, remove old images after 7 days)
- [ ] Create repository: `bridgeide-doorman`
  - [ ] Enable image scan on push
  - [ ] Enable lifecycle policy
- [ ] Create repository: `bridgeide-foundry`
  - [ ] Enable image scan on push
  - [ ] Enable lifecycle policy
- [ ] Create repository: `bridgeide-racketeer`
  - [ ] Enable image scan on push
  - [ ] Enable lifecycle policy
- [ ] Create repository: `bridgeide-cerberus`
  - [ ] Enable image scan on push
  - [ ] Enable lifecycle policy
- [ ] Create ECR access policy for ECS task role
- [ ] Test image push from CI/CD pipeline

### ECS Cluster
- [ ] Create ECS Cluster: `bridgeide-cluster`
  - [ ] Launch type: Fargate
  - [ ] Container insights: **Enabled**
- [ ] Create CloudWatch Log Groups:
  - [ ] `/ecs/bridgeide-frontend`
  - [ ] `/ecs/bridgeide-doorman`
  - [ ] `/ecs/bridgeide-foundry`
  - [ ] `/ecs/bridgeide-racketeer`
  - [ ] `/ecs/bridgeide-cerberus`
  - [ ] All with 30-day retention

### IAM Roles
- [ ] Create ECS Task Execution Role: `ecsTaskExecutionRole`
  - [ ] Policy: AmazonECSTaskExecutionRolePolicy
  - [ ] Add inline policy for Secrets Manager access
  - [ ] Add inline policy for ECR access
  - [ ] Add inline policy for CloudWatch Logs
- [ ] Create ECS Task Role (Frontend): `ecsTaskRole-frontend`
  - [ ] Policy: S3 access (submissions bucket)
  - [ ] Policy: CloudWatch Logs
  - [ ] Policy: CloudWatch custom metrics
- [ ] Create ECS Task Role (Doorman): `ecsTaskRole-doorman`
  - [ ] Policy: Secrets Manager (Canvas secret, JWT keys)
  - [ ] Policy: Parameter Store read
  - [ ] Policy: CloudWatch Logs
- [ ] Create ECS Task Role (Foundry): `ecsTaskRole-foundry`
  - [ ] Policy: ECR push/tag images
  - [ ] Policy: Secrets Manager read
  - [ ] Policy: Parameter Store read
  - [ ] Policy: CloudWatch Logs
- [ ] Create ECS Task Role (Racketeer): `ecsTaskRole-racketeer`
  - [ ] Policy: ECR pull
  - [ ] Policy: Secrets Manager read
  - [ ] Policy: Parameter Store read
  - [ ] Policy: S3 (exports bucket)
  - [ ] Policy: CloudWatch Logs
- [ ] Create ECS Task Role (Cerberus): `ecsTaskRole-cerberus`
  - [ ] Policy: Secrets Manager read
  - [ ] Policy: Parameter Store read
  - [ ] Policy: CloudWatch Logs
  - [ ] Policy: CloudWatch custom metrics

### ECS Task Definitions
For each service, create task definition with:
- [ ] Frontend Task Definition: `bridgeide-frontend`
- [ ] Doorman Task Definition: `bridgeide-doorman`
- [ ] Foundry Task Definition: `bridgeide-foundry`
- [ ] Racketeer Task Definition: `bridgeide-racketeer`
- [ ] Cerberus Task Definition: `bridgeide-cerberus`

Each should include:
- [ ] Correct container image from ECR
- [ ] Environment variables from Parameter Store
- [ ] Secrets from Secrets Manager
- [ ] CloudWatch Logs configuration
- [ ] Health check command and parameters
- [ ] Correct resource allocation (vCPU/memory)
- [ ] Task role assignment

### ECS Services
- [ ] Create service: `bridgeide-frontend`
  - [ ] Desired count: 3
  - [ ] Deployment configuration: Blue/Green
  - [ ] Auto-scaling: Target CPU 70%, Memory 80%
  - [ ] Min tasks: 2, Max tasks: 10
  - [ ] Service registrar: None (ALB handles routing)
  - [ ] Load balancer target group: `bridgeide-frontend`
  - [ ] Container port mapping: 3000
- [ ] Create service: `bridgeide-doorman`
  - [ ] Desired count: 2
  - [ ] Auto-scaling: 1-6 tasks
  - [ ] Load balancer target group: `bridgeide-doorman`
  - [ ] Container port mapping: 3334
- [ ] Create service: `bridgeide-foundry`
  - [ ] Desired count: 2
  - [ ] Auto-scaling: 1-4 tasks
  - [ ] Load balancer target group: `bridgeide-foundry`
  - [ ] Container port mapping: 3335
- [ ] Create service: `bridgeide-racketeer`
  - [ ] Desired count: 2
  - [ ] Auto-scaling: 1-4 tasks
  - [ ] Load balancer target group: `bridgeide-racketeer`
  - [ ] Container port mapping: 3333
- [ ] Create service: `bridgeide-cerberus`
  - [ ] Desired count: 2
  - [ ] Auto-scaling: 1-4 tasks
  - [ ] Load balancer target group: `bridgeide-cerberus`
  - [ ] Container port mapping: 3336

## Phase 5: Load Balancing & DNS (Week 3)

### Application Load Balancer
- [ ] Create ALB: `bridgeide-alb`
  - [ ] Scheme: Internet-facing
  - [ ] IP address type: IPv4
  - [ ] Subnets: Public subnets A & B
  - [ ] Security groups: ALB-SG
  - [ ] Enable access logs to S3
- [ ] Create Target Groups:
  - [ ] `bridgeide-frontend` (port 3000, HTTP)
    - [ ] Health check path: `/health`
    - [ ] Health check interval: 30s
    - [ ] Healthy threshold: 2
    - [ ] Unhealthy threshold: 3
    - [ ] Stickiness: **Enabled** (24h duration)
  - [ ] `bridgeide-doorman` (port 3334, HTTP)
  - [ ] `bridgeide-foundry` (port 3335, HTTP)
  - [ ] `bridgeide-racketeer` (port 3333, HTTP)
  - [ ] `bridgeide-cerberus` (port 3336, HTTP)

### ALB Listeners & Rules
- [ ] Create HTTPS Listener (port 443):
  - [ ] Default action: Forward to Frontend TG
  - [ ] Certificate: ACM certificate
  - [ ] SSL policy: ELBSecurityPolicy-TLS-1-2-2017-01
  - [ ] Rules (in order):
    - [ ] Path: `/api/doorman/*` → Doorman TG
    - [ ] Path: `/api/foundry/*` → Foundry TG
    - [ ] Path: `/api/racketeer/*` → Racketeer TG
    - [ ] Path: `/api/cerberus/*` → Cerberus TG
    - [ ] Default: → Frontend TG
- [ ] Create HTTP Listener (port 80):
  - [ ] Default action: Redirect to HTTPS (port 443)

### ACM Certificates
- [ ] Request public certificate: `bridgeide.example.com`
  - [ ] Subject alternative names:
    - [ ] `*.bridgeide.example.com`
    - [ ] `api.bridgeide.example.com`
    - [ ] `cdn.bridgeide.example.com`
  - [ ] Validation method: DNS
  - [ ] Validate certificate via Route 53 CNAME records
- [ ] Associate certificate with ALB HTTPS listener

### Route 53 DNS
- [ ] Create hosted zone: `bridgeide.example.com`
- [ ] Create DNS records:
  - [ ] A record (alias): `bridgeide.example.com` → ALB
  - [ ] A record (alias): `api.bridgeide.example.com` → ALB
  - [ ] CNAME: `cdn.bridgeide.example.com` → CloudFront distribution
  - [ ] CNAME: `admin.bridgeide.example.com` → ALB (if needed)
  - [ ] MX records (if sending email via SES)
  - [ ] TXT records (SPF, DKIM for email)
- [ ] Verify DNS propagation: `dig bridgeide.example.com`

## Phase 6: Storage & CDN (Week 3)

### S3 Buckets
- [ ] Create bucket: `bridgeide-data-us-west-2`
  - [ ] Versioning: **Enabled**
  - [ ] Server-side encryption: KMS
  - [ ] Block public access: **Enabled**
  - [ ] Lifecycle policy:
    - [ ] Transition to STANDARD_IA after 90 days
    - [ ] Transition to GLACIER after 180 days
    - [ ] Expiration after 2555 days (7 years)
- [ ] Create bucket: `bridgeide-static-us-west-2`
  - [ ] Versioning: **Enabled**
  - [ ] Server-side encryption: AES256
  - [ ] Block public access: **Enabled**
  - [ ] Lifecycle policy: Cleanup old builds
- [ ] Create bucket: `bridgeide-alb-logs`
  - [ ] Server-side encryption: AES256
  - [ ] Lifecycle policy: Expiration after 90 days
- [ ] Configure bucket CORS for CloudFront
- [ ] Create S3 bucket policies for ECS task role access
- [ ] Enable bucket logging to `bridgeide-alb-logs`

### CloudFront Distribution
- [ ] Create distribution: `bridgeide-cdn`
  - [ ] Origin: `bridgeide-static-us-west-2.s3.us-west-2.amazonaws.com`
  - [ ] Origin access identity: Create new OAI
  - [ ] Viewer protocol policy: Redirect HTTP to HTTPS
  - [ ] Compress objects: **Enabled**
  - [ ] Default TTL: 86400 (1 day)
  - [ ] Max TTL: 31536000 (1 year)
  - [ ] Certificate: ACM certificate for `cdn.bridgeide.example.com`
  - [ ] Domain names: `cdn.bridgeide.example.com`
  - [ ] Enable logging to S3 `bridgeide-alb-logs`

## Phase 7: Monitoring & Observability (Week 4)

### CloudWatch Logs
- [ ] Create log groups with 30-day retention:
  - [ ] `/ecs/bridgeide-frontend`
  - [ ] `/ecs/bridgeide-doorman`
  - [ ] `/ecs/bridgeide-foundry`
  - [ ] `/ecs/bridgeide-racketeer`
  - [ ] `/ecs/bridgeide-cerberus`
  - [ ] `/rds/aurora/bridgeide`
  - [ ] `/aws/elasticache/bridgeide/slow-log`
  - [ ] `/aws/elasticache/bridgeide/engine-log`
  - [ ] `/aws/vpc/flowlogs/bridgeide`
  - [ ] `/aws/alb/bridgeide-alb`
  - [ ] `/bridgeide/performance-metrics`
- [ ] Configure log group encryption: KMS

### CloudWatch Metrics & Alarms
- [ ] Create custom metrics namespace: `BridgeIDE`
- [ ] Create alarms:
  - [ ] ECS high CPU (> 80%)
  - [ ] ECS high memory (> 85%)
  - [ ] RDS high CPU (> 80%)
  - [ ] RDS high connections (> 400)
  - [ ] RDS replication lag (> 1 second)
  - [ ] Redis high CPU (> 75%)
  - [ ] Redis evictions (> 100/min)
  - [ ] ALB unhealthy hosts (> 0)
  - [ ] ALB high response time (> 1 second)
  - [ ] API error rate (> 5%)
  - [ ] Canvas API rate limit hits (> 10/hour)
- [ ] Create SNS topics for alarm notifications:
  - [ ] `bridgeide-critical-alerts`
  - [ ] `bridgeide-warnings`
- [ ] Subscribe email/Slack to SNS topics

### CloudWatch Dashboards
- [ ] Create dashboard: `BridgeIDE-Overview`
  - [ ] ECS CPU/Memory utilization
  - [ ] RDS CPU/connections
  - [ ] Redis CPU/evictions
  - [ ] ALB request count/latency
  - [ ] API error rate
- [ ] Create dashboard: `BridgeIDE-Alarms`
  - [ ] Active alarms widget
  - [ ] Recent alarm history

### AWS X-Ray
- [ ] Deploy X-Ray daemon as ECS sidecar container
- [ ] Create X-Ray sampling rules:
  - [ ] High volume (1% sampling, min 1 per second)
  - [ ] Canvas API (10% sampling, min 5 per second)
  - [ ] Error responses (100% sampling)
- [ ] Configure X-Ray logging in each service
- [ ] Create X-Ray service map dashboard

### CloudTrail & Audit Logging
- [ ] Enable CloudTrail for all API calls
- [ ] Create S3 bucket for CloudTrail logs: `bridgeide-cloudtrail-logs`
- [ ] Enable RDS audit logging (PostgreSQL log_statement)
- [ ] Enable S3 access logging
- [ ] Enable VPC Flow Logs to CloudWatch Logs

## Phase 8: Testing & Validation

### Health Checks
- [ ] Verify ALB target group health:
  - [ ] Frontend: Healthy
  - [ ] Doorman: Healthy
  - [ ] Foundry: Healthy
  - [ ] Racketeer: Healthy
  - [ ] Cerberus: Healthy
- [ ] Test service-to-service connectivity:
  - [ ] Frontend → Doorman (auth)
  - [ ] Frontend → Foundry (project mgmt)
  - [ ] Frontend → Racketeer (container exec)
  - [ ] Doorman → Canvas API
  - [ ] Cerberus → Canvas API
- [ ] Test database connectivity from ECS
- [ ] Test Redis connectivity from ECS

### Functional Testing
- [ ] Test web UI access: `https://bridgeide.example.com`
- [ ] Test Canvas OAuth flow
- [ ] Test project creation
- [ ] Test container execution (shell access)
- [ ] Test IDE real-time features (WebSocket)
- [ ] Test file uploads (S3)
- [ ] Test API endpoints via curl/Postman

### Performance & Load Testing
- [ ] Run load test (target: 100 concurrent users)
- [ ] Measure API response times (target: < 500ms p95)
- [ ] Verify auto-scaling triggers
- [ ] Monitor resource utilization
- [ ] Generate performance report

### Disaster Recovery Testing
- [ ] Test RDS failover (manual)
- [ ] Test RDS restore from snapshot
- [ ] Test Redis failover
- [ ] Test ECS service recovery
- [ ] Document recovery time objectives (RTO)

## Phase 9: Security & Hardening

### Access Control
- [ ] Review IAM policies (least privilege)
- [ ] Test service-specific permissions
- [ ] Set up MFA for all IAM users
- [ ] Implement resource-based policies (S3, RDS)

### Network Security
- [ ] Verify security group rules are restrictive
- [ ] Enable VPC Flow Logs for monitoring
- [ ] Review and test firewall/WAF rules (optional)
- [ ] Implement network segmentation

### Encryption & Secrets
- [ ] Verify encryption at rest (RDS, Redis, S3)
- [ ] Verify encryption in transit (TLS)
- [ ] Rotate secrets and test rotation
- [ ] Review KMS key permissions

### Compliance & Audit
- [ ] Run AWS Config rules
- [ ] Review CloudTrail logs for unauthorized access
- [ ] Generate compliance report (FERPA, SOC2, etc.)
- [ ] Schedule regular security audits

## Phase 10: Production Handoff

### Documentation
- [ ] Update runbook with AWS-specific procedures
- [ ] Document incident response procedures
- [ ] Create on-call playbooks
- [ ] Document backup/restore procedures
- [ ] Update capacity planning documentation

### Team Training
- [ ] Train ops team on AWS console
- [ ] Train on deployment procedures
- [ ] Train on troubleshooting/debugging
- [ ] Train on cost monitoring

### Monitoring Setup
- [ ] Verify all alarms are configured
- [ ] Verify on-call notifications working
- [ ] Set up dashboards for daily ops
- [ ] Verify log retention policies

### Final Checks
- [ ] Security review: PASSED
- [ ] Performance testing: PASSED
- [ ] Disaster recovery test: PASSED
- [ ] Documentation review: APPROVED
- [ ] Team sign-off: APPROVED
- [ ] Go-live approval: APPROVED

## Rollback Plan

If critical issues arise:

1. [ ] Traffic switched back to Docker Compose environment
2. [ ] RDS database reverted to last known good snapshot
3. [ ] Root cause analysis initiated
4. [ ] Fix implemented and tested in staging
5. [ ] Re-cutover to AWS scheduled

---

**Checklist Last Updated:** March 6, 2026
**Status:** Ready for deployment
**Estimated Timeline:** 4 weeks (can be accelerated to 3 weeks with parallel work)

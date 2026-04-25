# BridgeIDE — EC2 Deployment Guide

This guide covers deploying BridgeIDE on a single Ubuntu EC2 instance using Docker Compose, nginx, and Let's Encrypt (certbot). For a full scalable AWS setup (ECS, RDS, ElastiCache, ALB), see [docs/AWS-DEPLOYMENT-CHECKLIST.md](docs/AWS-DEPLOYMENT-CHECKLIST.md).

---

## Prerequisites

### EC2 Instance
- **OS:** Ubuntu 22.04 or 24.04 LTS
- **Size:** At minimum `t3.medium` (2 vCPU, 4GB RAM); `t3.large` or better recommended for production
- **Storage:** 30GB+ on the root volume (Docker images add up)
- **Elastic IP:** Allocate and associate one so the IP doesn't change on restart

### Security Group (Inbound Rules)
Only these ports need to be publicly open — everything else stays closed:

| Port | Protocol | Source    | Purpose                    |
|------|----------|-----------|----------------------------|
| 22   | TCP      | Your IP   | SSH access                 |
| 80   | TCP      | 0.0.0.0/0 | HTTP (certbot + redirect)  |
| 443  | TCP      | 0.0.0.0/0 | HTTPS (nginx → frontend)   |

Ports 3000, 3333–3336, 5432, and 6379 do **not** need to be open — they're only used internally between Docker containers and by nginx on the host.

### DNS
Point your domain's **A record** to the EC2 Elastic IP before running certbot.

```
bridgeide.org    A    <EC2 Elastic IP>
www.bridgeide.org    A    <EC2 Elastic IP>
```

---

## 1. Install Dependencies

SSH into your instance, then run:

```bash
sudo apt update && sudo apt upgrade -y

# Install nginx and certbot
sudo apt install -y nginx certbot python3-certbot-nginx

# Install Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker  # apply group change without logging out
```

---

## 2. Clone the Repository

```bash
git clone <repo-url> ~/BridgeIDE
cd ~/BridgeIDE
```

---

## 3. Configure Environment Variables

```bash
cp .env.local .env
nano .env  # or use your preferred editor
```

Update every value that has a placeholder. At minimum, change:

| Variable | What to set |
|---|---|
| `FRONTEND_URL` | `https://bridgeide.org` |
| `DB_PASSWORD` | A strong random password |
| `DOORMAN_SECRET_KEY` | A long random secret (32+ chars) |
| `DOORMAN_TOKEN_ENCRYPTION_KEY` | A Fernet key — generate with `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `CANVAS_CLIENT_SECRET` | Your Canvas LMS OAuth secret |
| `CERBERUS_INTERNAL_TOKEN` | A strong random token |
| `NODE_ENV` | `production` |
| `NEXT_PUBLIC_RACKETEER_URL` | `https://bridgeide.org` (nginx routes internally) — or keep as `http://localhost:3333` if not proxying API calls through nginx |

---

## 4. Set Up nginx

```bash
sudo cp nginx/bridgeide.conf /etc/nginx/sites-available/bridgeide
sudo ln -s /etc/nginx/sites-available/bridgeide /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default

sudo nginx -t && sudo systemctl reload nginx
```

---

## 5. Issue TLS Certificate with Certbot

DNS must be pointing to the instance before this step.

```bash
sudo certbot --nginx -d bridgeide.org -d www.bridgeide.org
```

Certbot will verify domain ownership, issue the certificate, and **append the full HTTPS server block** (with SSL config and proxy settings) to the nginx config automatically.

After it completes, open the config and add the WebSocket and timeout settings inside the `location /` block that certbot generated:

```bash
sudo nano /etc/nginx/sites-available/bridgeide
```

Find the `location / {` block inside the new HTTPS server and add these lines:

```nginx
proxy_http_version 1.1;
proxy_set_header Upgrade    $http_upgrade;
proxy_set_header Connection "upgrade";
proxy_set_header X-Real-IP         $remote_addr;
proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_read_timeout  3600s;
proxy_send_timeout  3600s;
```

Then test and reload:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

Verify auto-renewal is active:
```bash
sudo systemctl status certbot.timer
sudo certbot renew --dry-run
```

---

## 6. Start the Application

```bash
cd ~/BridgeIDE
docker compose --profile seed up seeder
bash deploy.sh
```

`deploy.sh` will build all Docker images and start services with `docker compose up -d`. Check that everything is healthy:

```bash
docker compose ps
docker compose logs -f  # stream logs; Ctrl+C to exit
```

Individual service logs:
```bash
docker compose logs doorman
docker compose logs foundry
docker compose logs cerberus
docker compose logs racketeer
docker compose logs frontend
```

---

## 7. Verify the Deployment

```bash
# nginx is running
sudo systemctl status nginx

# All containers are healthy
docker compose ps

# Frontend is reachable through nginx
curl -I https://bridgeide.org

# Doorman health (internal)
curl http://localhost:3334/health

# Foundry health (internal)
curl http://localhost:3335/health

# Racketeer health (internal)
curl http://localhost:3333/health

# Cerberus health (internal)
curl http://localhost:3336/health
```

---

## Updating the Application

```bash
cd ~/BridgeIDE
git pull origin main
docker compose up -d --build
```

This rebuilds changed images and restarts only the affected containers with zero downtime for unaffected services.

---

## Troubleshooting

**nginx fails to start after certbot**
```bash
sudo nginx -t          # check for config syntax errors
sudo journalctl -u nginx --no-pager -n 50
```

**A container is unhealthy**
```bash
docker compose ps                        # see which service
docker compose logs <service-name>       # see why
docker compose restart <service-name>    # restart it
```

**Certificate renewal fails**
Port 80 must be open in the Security Group and nginx must be running. Certbot uses port 80 for renewal even when the site is on HTTPS.

**Database connection errors**
The `db` container takes ~10s to initialize on first boot. If services start before it's ready, restart them:
```bash
docker compose restart doorman foundry
```

**Out of disk space**
Docker accumulates old images over time:
```bash
docker system prune -f   # remove stopped containers and dangling images
```

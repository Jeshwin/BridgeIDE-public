#!/usr/bin/env bash
# deploy.sh — BridgeIDE EC2 deployment script
# Run this inside a clone of the repo on an Ubuntu 22.04/24.04 EC2 instance.
# Usage: bash deploy.sh

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAIN_BRANCH="main"

echo "==> BridgeIDE deployment starting..."
echo "    Repo dir: $REPO_DIR"

# ─── 1. Install prerequisites ────────────────────────────────────────────────

install_docker() {
  echo "==> Installing Docker Engine and docker-compose-plugin..."

  sudo apt-get update -y
  sudo apt-get install -y \
    ca-certificates \
    curl \
    gnupg \
    git

  # Add Docker's official GPG key
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
    | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg

  # Add Docker apt repository
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
    https://download.docker.com/linux/ubuntu \
    $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

  sudo apt-get update -y
  sudo apt-get install -y \
    docker-ce \
    docker-ce-cli \
    containerd.io \
    docker-buildx-plugin \
    docker-compose-plugin

  # Enable and start Docker
  sudo systemctl enable docker
  sudo systemctl start docker

  # Add current user to docker group so we can run docker without sudo
  sudo usermod -aG docker "$USER"
  echo "    NOTE: Log out and back in (or run 'newgrp docker') for group change to take effect."
}

if ! command -v docker &>/dev/null; then
  install_docker
else
  echo "==> Docker already installed: $(docker --version)"
fi

if ! docker compose version &>/dev/null; then
  echo "==> docker-compose-plugin not found. Installing..."
  sudo apt-get update -y
  sudo apt-get install -y docker-compose-plugin
else
  echo "==> docker compose already available: $(docker compose version)"
fi

# ─── 2. Pull latest code from main ───────────────────────────────────────────

echo "==> Updating repository to latest $MAIN_BRANCH..."
cd "$REPO_DIR"
git fetch origin
git checkout "$MAIN_BRANCH"
git pull origin "$MAIN_BRANCH"

# ─── 3. Set up .env ──────────────────────────────────────────────────────────

if [ ! -f "$REPO_DIR/.env" ]; then
  echo "==> No .env file found. Copying .env.example as a starting point..."
  cp "$REPO_DIR/.env.example" "$REPO_DIR/.env"
  echo "    WARNING: .env has been created from .env.example."
  echo "    Edit $REPO_DIR/.env and set real secrets before running in production:"
  echo "      - DB_PASSWORD"
  echo "      - DOORMAN_SECRET_KEY"
  echo "      - DOORMAN_TOKEN_ENCRYPTION_KEY"
  echo "      - CANVAS_CLIENT_SECRET"
else
  echo "==> Existing .env found, leaving it untouched."
fi

# ─── 4. Build and start services ─────────────────────────────────────────────

echo "==> Building and starting Docker services..."

# Run docker with sudo if current user isn't in the docker group yet
DOCKER_CMD="docker"
if ! docker info &>/dev/null 2>&1; then
  echo "    Current user not yet in docker group, falling back to sudo docker..."
  DOCKER_CMD="sudo docker"
fi

$DOCKER_CMD compose -f "$REPO_DIR/docker-compose.yml" pull --ignore-pull-failures || true
$DOCKER_CMD compose -f "$REPO_DIR/docker-compose.yml" up -d --build

echo ""
echo "==> Services status:"
$DOCKER_CMD compose -f "$REPO_DIR/docker-compose.yml" ps

echo ""
echo "==> Deployment complete!"
echo "    Frontend:  http://<EC2-public-IP>:3000"
echo "    Doorman:   http://<EC2-public-IP>:3334"
echo "    Foundry:   http://<EC2-public-IP>:3335"
echo "    Racketeer: http://<EC2-public-IP>:3333"
echo ""
echo "    Make sure your EC2 security group allows inbound traffic on ports 3000, 3333, 3334, 3335."

#!/usr/bin/env bash
# Usage:
#   ./reset.sh           — full reset, keeps built images (faster next startup)
#   ./reset.sh --images  — full reset including all locally built images
set -euo pipefail

REMOVE_IMAGES=false
for arg in "$@"; do
  case $arg in
    --images) REMOVE_IMAGES=true ;;
  esac
done

echo "==> Stopping and removing core services and named volumes..."
docker compose down -v --remove-orphans

echo "==> Removing dynamic project containers..."
CONTAINERS=$(docker ps -aq --filter "label=bridgeide.managed=true")
if [ -n "$CONTAINERS" ]; then
  docker rm -f $CONTAINERS
else
  echo "    None found."
fi

echo "==> Removing dynamic project networks..."
NETWORKS=$(docker network ls -q --filter "label=bridgeide.managed=true")
if [ -n "$NETWORKS" ]; then
  docker network rm $NETWORKS
else
  echo "    None found."
fi

echo "==> Removing dynamic project volumes..."
VOLUMES=$(docker volume ls -q --filter "label=bridgeide.managed=true")
if [ -n "$VOLUMES" ]; then
  docker volume rm $VOLUMES
else
  echo "    None found."
fi

echo "==> Removing environment images (bridgeide-env-*)..."
ENV_IMAGES=$(docker images -q "bridgeide-env-*" 2>/dev/null || true)
if [ -n "$ENV_IMAGES" ]; then
  docker rmi -f $ENV_IMAGES
else
  echo "    None found."
fi

if [ "$REMOVE_IMAGES" = true ]; then
  echo "==> Removing built service images..."
  SERVICE_IMAGES=$(docker images -q --filter "reference=bridgeide-*" 2>/dev/null || true)
  PROJ_IMAGES=$(docker images -q "example-project" "theroost-project" 2>/dev/null || true)
  ALL_IMAGES=$(printf '%s\n' $SERVICE_IMAGES $PROJ_IMAGES | sort -u | grep -v '^$' || true)
  if [ -n "$ALL_IMAGES" ]; then
    echo "$ALL_IMAGES" | xargs docker rmi -f
  else
    echo "    None found."
  fi
fi

echo ""
echo "Reset complete. Run 'docker compose up --build' to start fresh."

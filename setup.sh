#!/usr/bin/env bash
# Creates .env with random secrets (first run only), then builds and starts Morolo.
set -euo pipefail
cd "$(dirname "$0")"

docker compose version >/dev/null 2>&1 || { echo "Docker with Compose v2 is required."; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker is not running. Start it and try again."; exit 1; }

touch .env && chmod 600 .env
for name in JWT_SECRET_KEY DB_PASSWORD MINIO_PASSWORD; do
    grep -q "^$name=" .env || echo "$name=$(openssl rand -hex 32)" >> .env
done

docker compose up -d --build --wait backend worker frontend

setting() { grep "^$1=" .env | cut -d= -f2 || true; }
web=$(setting FRONTEND_PORT); api=$(setting BACKEND_PORT)
echo
echo "Morolo:   http://localhost:${web:-3000}"
echo "API docs: http://localhost:${api:-8000}/docs"
echo "Stop with: docker compose down"

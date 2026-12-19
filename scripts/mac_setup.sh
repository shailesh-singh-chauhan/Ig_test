#!/bin/bash
# One-command setup on your Mac (run from the repo folder):   bash scripts/mac_setup.sh
# Checks Docker, creates .env with a fresh STUDIO_TOKEN, builds and starts n8n + studio.
set -e
cd "$(dirname "$0")/.."

say() { printf "\n\033[1m%s\033[0m\n" "$1"; }

say "1/4 Checking Docker Desktop"
if ! command -v docker >/dev/null 2>&1; then
  echo "Docker isn't installed. Install Docker Desktop (Mac with Intel chip) from docker.com, open it, then run this again."
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Docker is installed but not running. Open Docker Desktop, wait for 'Docker Desktop is running', then run this again."
  exit 1
fi
echo "OK"

say "2/4 Preparing settings (.env)"
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi
if ! grep -q '^STUDIO_TOKEN=..*' .env; then
  token=$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 32)
  if grep -q '^STUDIO_TOKEN=' .env; then
    sed -i '' "s/^STUDIO_TOKEN=.*/STUDIO_TOKEN=${token}/" .env
  else
    printf "\nSTUDIO_TOKEN=%s\n" "$token" >> .env
  fi
  echo "Generated STUDIO_TOKEN"
fi
echo "OK (fill in your keys in .env later; nothing secret is ever committed)"

say "3/4 Building and starting n8n + studio (first time: 5-15 minutes)"
docker compose up -d --build

say "4/4 Checking the studio"
for i in $(seq 1 30); do
  if curl -fs http://127.0.0.1:8765/health >/dev/null 2>&1; then
    echo "Studio is up."
    break
  fi
  sleep 2
done
curl -fs http://127.0.0.1:8765/health || echo "Studio didn't answer yet: run 'docker compose logs studio' to see why."

say "Done"
echo "n8n:    http://localhost:5678   (open it and create your owner account)"
echo "Studio: http://localhost:8765/health"
echo "Stop:   docker compose down      Start again: docker compose up -d"

#!/usr/bin/env bash
# Checks why Itera might not start. Run from anywhere: scripts/doctor.sh
cd "$(dirname "$0")/.." || exit 1
fixes=0
ok()   { echo "OK    $1"; }
note() { echo "NOTE  $1"; }
fix()  { echo "FIX   $1"; echo "      -> $2"; fixes=$((fixes + 1)); }

fileval() { # fileval FILE KEY DEFAULT : value from an env file (BOM/CRLF/quotes safe)
  local v
  v=$(sed 's/^\xEF\xBB\xBF//' "$1" 2>/dev/null | tr -d '\r' | grep -E "^$2=" | tail -n1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//')
  echo "${v:-$3}"
}
envval() { fileval .env "$1" "$2"; } # envval KEY DEFAULT : value from .env

# 1. Docker
docker_up=0
if ! command -v docker >/dev/null 2>&1; then
  fix "Docker is not installed." "Install Docker Desktop from https://www.docker.com/products/docker-desktop and start it."
elif ! docker info >/dev/null 2>&1; then
  fix "Docker is installed but not running." "Start Docker Desktop and wait until it says it is running."
else
  docker_up=1; ok "Docker is running"
fi

# 2. .env
if [ -f .env ]; then
  ok ".env exists"
elif [ -f .env.example ]; then
  cp .env.example .env && ok ".env was missing; created it from .env.example"
else
  fix ".env and .env.example are both missing." "Re-clone the repository."
fi

# 2b. Upgrade from the old setup: itera-backend/.env is no longer read
if [ -f .env ] && [ -f itera-backend/.env ]; then
  moved=""
  for key in GROQ_API_KEY YOUTUBE_API_KEY ADMIN_EMAILS; do
    if [ -n "$(fileval itera-backend/.env $key '')" ] && [ -z "$(envval $key '')" ]; then moved="$moved $key"; fi
  done
  if [ -n "$moved" ]; then
    fix "itera-backend/.env has a value that .env does not:$moved. That old file is no longer read." "Copy those lines into .env (the repo root file), then run: docker compose up -d"
  fi
fi

# 3. Ports
web_port=$(envval WEB_PORT 8080); api_port=$(envval API_PORT 8000)
ours=""
if [ "$docker_up" = 1 ]; then
  ours="$(docker compose port web 80 2>/dev/null) $(docker compose port api 8000 2>/dev/null)"
fi
for pair in "web:$web_port:WEB_PORT" "api:$api_port:API_PORT"; do
  IFS=: read -r name port var <<<"$pair"
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
    if [[ "$ours" == *":$port"* ]]; then
      ok "Port $port ($name) is used by Itera"
    else
      fix "Port $port ($var) is already used by another program." "Open .env, change $var to a free number (for example $((port + 1))), then run: docker compose up --build"
    fi
  else
    ok "Port $port ($name) is free"
  fi
done

# 4. Compose state
if [ "$docker_up" = 1 ]; then
  running=$(docker compose ps --status running --services 2>/dev/null | wc -l | tr -d ' ')
  if [ "$running" -ge 3 ]; then
    ok "Itera containers are running ($running of 3)"
  else
    fix "Itera is not fully running ($running of 3 containers)." "Run: docker compose up --build   (then: docker compose logs api)"
  fi
else
  fix "Cannot check Itera containers without Docker." "Fix the Docker problem above first."
fi

# 5. API health
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "http://localhost:$api_port/health" 2>/dev/null)
if [ "$code" = "200" ]; then
  ok "API answers on http://localhost:$api_port/health"
else
  fix "API did not answer on http://localhost:$api_port/health (got: ${code:-no response})." "Run: docker compose logs api"
fi

# 6. Optional keys
[ -z "$(envval GROQ_API_KEY '')" ] && note "GROQ_API_KEY is empty: Itera runs, but AI features are limited. Add a free key from https://console.groq.com to .env."
[ -z "$(envval YOUTUBE_API_KEY '')" ] && note "YOUTUBE_API_KEY is empty: AI-written pathways have no videos."

echo
if [ "$fixes" -eq 0 ]; then echo "All good. Open http://localhost:$web_port"; else echo "$fixes thing(s) to fix (see FIX lines above)."; fi
[ "$fixes" -eq 0 ]

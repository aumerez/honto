#!/bin/bash
# Generates a new API key, revokes the previous one and restarts the service.
# The new key is saved in ~/opensign/CREDENCIALES-api.txt (600).
set -euo pipefail
cd "$(dirname "$0")"
umask 077
KEY="hos_$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')"
HASH=$(printf '%s' "$KEY" | sha256sum | cut -d' ' -f1)
sed -i "s/^API_KEY_SHA256=.*/API_KEY_SHA256=$HASH/" .env
printf '# OpenSign REST API  https://sign.honto.ai:8443/api/v1  (header X-API-Key). Owner user: api@honto.ai\nAPI_KEY %s\n' "$KEY" > ../CREDENCIALES-api.txt
docker compose up -d --force-recreate >/dev/null 2>&1
echo "New key saved in ~/opensign/CREDENCIALES-api.txt; the previous one no longer works."

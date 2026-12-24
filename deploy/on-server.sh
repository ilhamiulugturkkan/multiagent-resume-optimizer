#!/bin/bash
# Runs on the server as root. deploy.sh puts TAG and COMPOSE_B64 above this line.
set -euo pipefail
umask 077 # everything written here is for root only
mkdir -p /opt/resumeopt
cd /opt/resumeopt
base64 -d <<<"$COMPOSE_B64" > compose.yml

# Database passwords: made here once, and never leave the server
if [ ! -s .env ]; then
  printf 'DB_OWNER_PASSWORD=%s\nDB_APP_PASSWORD=%s\n' "$(openssl rand -hex 24)" "$(openssl rand -hex 24)" > .env
fi

# The Claude key, read from Key Vault with the server's own identity
ANTHROPIC_API_KEY=$(python3 - <<'PY'
import json, urllib.request
def get(url, headers):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15))
token = get("http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01"
            "&resource=https://vault.azure.net", {"Metadata": "true"})["access_token"]
print(get("https://resumeopt-kv.vault.azure.net/secrets/anthropic-api-key?api-version=7.4",
          {"Authorization": f"Bearer {token}"})["value"])
PY
)
export TAG ANTHROPIC_API_KEY

docker compose --profile deploy pull --quiet
docker compose run --rm migrate >/dev/null
docker compose up -d --wait --wait-timeout 180 --remove-orphans
docker image prune -af --filter until=168h >/dev/null # last week's versions stay, for going back
docker compose ps --format 'table {{.Service}}\t{{.Status}}'
echo "DEPLOYED $TAG"

#!/bin/bash
# Puts a version on the server, through your own Azure login (az login).
#   deploy/deploy.sh            the latest commit on main
#   deploy/deploy.sh <commit>   any earlier one: how to go back
# CI must have published that commit's images first.
set -euo pipefail
cd "$(dirname "$0")"

if [ $# -eq 0 ]; then git fetch -q origin main; fi
tag=$(git rev-parse --verify "${1:-origin/main}^{commit}")
echo "Deploying $(git log -1 --format='%h %s' "$tag")"

script=$(mktemp)
trap 'rm -f "$script"' EXIT
{
  echo '#!/bin/bash'
  echo "TAG=$tag"
  echo "COMPOSE_B64=$(base64 < compose.yml | tr -d '\n')"
  tail -n +2 on-server.sh
} > "$script"

out=$(az vm run-command invoke -g resumeopt-rg -n resumeopt-server --command-id RunShellScript \
  --scripts "@$script" --query 'value[0].message' -o tsv)
echo "$out"
# Azure reports success even when the script failed
grep -q "^DEPLOYED $tag" <<<"$out" || { echo "Deploy FAILED" >&2; exit 1; }

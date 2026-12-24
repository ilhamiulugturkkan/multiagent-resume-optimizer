#!/bin/bash
# How many people visited resumeopt.com, per day (UTC).
#   deploy/visits.sh        the last 14 days
#   deploy/visits.sh 30     the last 30 (at most 60)
set -euo pipefail
days=${1:-14}
[[ $days =~ ^[0-9]{1,2}$ ]] && ((10#$days >= 1 && 10#$days <= 60)) || { echo "Days: a number from 1 to 60" >&2; exit 1; }

script=$(mktemp)
trap 'rm -f "$script"' EXIT
{
  echo '#!/bin/bash'
  echo "DAYS=$((10#$days)) python3 - <<'PY'"
  cat "$(dirname "$0")/visits.py"
  echo 'PY'
} > "$script"

az vm run-command invoke -g resumeopt-rg -n resumeopt-server --command-id RunShellScript \
  --scripts "@$script" --query 'value[0].message' -o tsv | sed '/^Enable succeeded/d; /^\[std/d; /^$/d'

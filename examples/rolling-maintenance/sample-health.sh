#!/usr/bin/env bash
set -euo pipefail
ctx=${1:?컨텍스트}
via=${2:?교체하지 않는 TabletServer 번호}
base=$(cd "$(dirname "$0")" && pwd)
for ((i=0; i<12; i++)); do
  date -u '+%FT%TZ'
  bash "$base/health.sh" "$ctx" "$via" || true
  sleep 1
done

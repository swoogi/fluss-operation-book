#!/usr/bin/env bash
set -euo pipefail
out=${1:?session.sh RUN_DIRECTORY STEP}
step=${2:?SQL 단계 지정}
case "$step" in
  baseline|pending|changed|restored|write|read) ;;
  *) exit 2 ;;
esac
source "$(dirname "$0")/context.sh"
cat "$base/../steady-state/sql/connect.sql" "$base/sql/$step.sql" |
  kubectl --context "$ctx" -n "$ns" exec -i flink-client -- \
    timeout --kill-after=5s 150s /opt/flink/bin/sql-client.sh -f /dev/stdin |
  tee "$out/$step-sql.log"
if grep -Eq '\[ERROR\]|Could not execute SQL statement' "$out/$step-sql.log"; then
  exit 1
fi

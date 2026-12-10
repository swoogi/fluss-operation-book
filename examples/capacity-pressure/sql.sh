#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
step=${2:?create/batch-1/batch-2/read}
base=$(cd "$(dirname "$0")" && pwd)
ctx=kind-$(cat "$out/kind-name")
k=(kubectl --kubeconfig "$out/kubeconfig" --context "$ctx" -n fluss-capacity)
uid=$(cat "$out/namespace-uid")
[[ -n $uid && $uid == "$("${k[@]}" get namespace fluss-capacity -o jsonpath='{.metadata.uid}')" ]]
case "$step" in
  create|read) sql=$(cat "$base/sql/$step.sql");;
  batch-1) sql=$(sed 's/__OFFSET__/0/g' "$base/sql/batch.sql");;
  batch-2) sql=$(sed 's/__OFFSET__/16384/g' "$base/sql/batch.sql");;
  *) exit 2 ;;
esac
stamp=$(mktemp "$out/sql.XXXXXXXX")
{ cat "$base/../steady-state/sql/connect.sql"; printf '%s\n' "$sql"; } |
  "${k[@]}" exec -i flink-client -- timeout --kill-after=5s 150s \
    /opt/flink/bin/sql-client.sh -f /dev/stdin 2>&1 | tee "$stamp"
if grep -Fq '[ERROR]' "$stamp"; then exit 1; fi
if [[ $step == batch-* ]]; then
  grep -Fq 'Complete execution of the SQL update statement.' "$stamp"
fi

#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
step=${2:?create/read/write}
ctx=$(cat "$out/kube-context")
base=$(cd "$(dirname "$0")" && pwd)
k=(kubectl --context "$ctx" -n fluss-roll)
uid=$(cat "$out/namespace-uid")
[[ -n $uid && $uid == "$("${k[@]}" get ns fluss-roll -o jsonpath='{.metadata.uid}')" ]]
case "$step" in
  create|read) sql=$(cat "$base/sql/$step.sql");;
  write)
    id=${3:?입력 ID 900~903}
    [[ $id =~ ^90[0-3]$ ]]
    sql="INSERT INTO ops.roll_events VALUES ($id, 'step-$id');";;
  *) exit 2;;
esac
stamp=$(mktemp "$out/sql.XXXXXXXX")
{ cat "$base/../steady-state/sql/connect.sql"; printf '%s\n' "$sql"; } |
  "${k[@]}" exec -i flink-client -- timeout --kill-after=5s 150s \
    /opt/flink/bin/sql-client.sh -f /dev/stdin 2>&1 | tee "$stamp"
! grep -Fq '[ERROR]' "$stamp"

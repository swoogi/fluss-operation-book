#!/usr/bin/env bash
set -euo pipefail
out=${1:?session.sh RUN_DIRECTORY create/write/read}
action=${2:?SQL 단계 지정}
case "$action" in create|write|read) ;; *) exit 2 ;; esac
base=$(cd "$(dirname "$0")" && pwd)
ctx=$(cat "$out/kube-context")
uid=$(cat "$out/namespace-uid")
k=(kubectl --context "$ctx" -n fluss-baseline)
[[ -n $uid && $uid == "$("${k[@]}" get ns fluss-baseline -o jsonpath='{.metadata.uid}')" ]]
cat "$base/sql/connect.sql" "$base/sql/$action.sql" |
  "${k[@]}" exec -i flink-client -- timeout --kill-after=5s 150s \
    /opt/flink/bin/sql-client.sh -f /dev/stdin

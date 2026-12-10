#!/usr/bin/env bash
set -euo pipefail
out=${1:?session.sh RUN_DIRECTORY admin/reader/invalid SQL_NAME}
identity=${2:?사용할 클라이언트 Pod 지정}
action=${3:?실행할 SQL 이름 지정}
case "$identity" in admin|reader|invalid) ;; *) exit 2 ;; esac
case "$action" in initialize|grant|revoke|acl|describe|read) ;; *) exit 2 ;; esac
base=$(cd "$(dirname "$0")" && pwd)
ctx=$(cat "$out/kube-context")
k=(kubectl --context "$ctx" -n fluss-access)
uid=$(cat "$out/namespace-uid")
[[ -n $uid && $uid == "$("${k[@]}" get ns fluss-access -o jsonpath='{.metadata.uid}')" ]]
cat "$base/sql/connect.sql" "$base/sql/$action.sql" |
  "${k[@]}" exec -i "client-$identity" -- timeout --kill-after=5s 100s \
    /opt/flink/bin/sql-client.sh -f /dev/stdin

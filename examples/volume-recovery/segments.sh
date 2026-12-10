#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
shift
(( $# > 0 )) || exit 2
ctx=$(cat "$out/kube-context")
k=(kubectl --context "$ctx" -n fluss-volume)
uid=$(cat "$out/namespace-uid")
[[ -n $uid && $uid == "$("${k[@]}" get ns fluss-volume -o jsonpath='{.metadata.uid}')" ]]
for pod in "$@"; do
  [[ $pod =~ ^tablet-server-[0-2]$ ]]
  echo "$pod"
  "${k[@]}" exec "$pod" -c fluss-tablet -- sh -ec \
    'find /tmp/fluss/data/ops -name "*.log" -exec sha256sum {} \;'
done

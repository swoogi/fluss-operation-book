#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
shift
metric=sha256sum
if [[ ${1:-} == --sizes ]]; then
  metric='wc'
  shift
fi
(( $# > 0 )) || exit 2
ctx=$(cat "$out/kube-context")
k=(kubectl --kubeconfig "$out/kubeconfig" --context "$ctx" -n fluss-volume)
uid=$(cat "$out/namespace-uid")
[[ -n $uid && $uid == "$("${k[@]}" get ns fluss-volume -o jsonpath='{.metadata.uid}')" ]]
table_id=$(python3 -c 'import json,sys; print(int(json.load(open(sys.argv[1]))["table_id"]))' "$out/before.json")
dir="/tmp/fluss/data/ops/volume_events-$table_id/log-0"
for pod in "$@"; do
  [[ $pod =~ ^tablet-server-[0-2]$ ]]
  if [[ $metric == wc ]]; then
    "${k[@]}" exec "$pod" -c fluss-tablet -- find "$dir" -type f -name '*.log' -exec wc -c '{}' \;
  else
    echo "$pod"
    "${k[@]}" exec "$pod" -c fluss-tablet -- sh -ec '
      for file in "$1"/*.log; do
        size=$(wc -c < "$file")
        hash=$(sha256sum "$file")
        printf "%s %s\n" "$size" "$hash"
      done' sh "$dir"
  fi
done

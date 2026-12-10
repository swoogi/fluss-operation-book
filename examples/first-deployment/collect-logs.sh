#!/usr/bin/env bash
set -euo pipefail
ctx=${1:?usage: collect-logs.sh CONTEXT NAMESPACE RUN_DIR POD_OR_WORKLOAD...}
ns=${2:?namespace required}
out=${3:?run directory required}
shift 3
(( $# > 0 )) || exit 2
logs=$(mktemp -d "$out/pod-logs.XXXXXXXX")
printf '로그 저장 위치: %s\n' "$logs"
status=0
for resource in "$@"; do
  name=${resource//\//_}
  if kubectl --context "$ctx" -n "$ns" --request-timeout=20s logs "$resource" \
      > "$logs/$name.partial" 2> "$logs/$name.err"; then
    mv "$logs/$name.partial" "$logs/$name.log"
  else
    printf '로그 수집 실패: %s (%s/%s.err)\n' "$resource" "$logs" "$name" >&2
    status=1
  fi
done
exit "$status"

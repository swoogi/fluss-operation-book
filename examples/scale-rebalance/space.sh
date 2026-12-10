#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
ctx=$(cat "$out/kube-context")
k=(kubectl --context "$ctx" -n fluss-scale --request-timeout=20s)
uid=$("${k[@]}" get namespace fluss-scale -o jsonpath='{.metadata.uid}')
[[ -n $uid && $uid == "$(cat "$out/namespace-uid")" ]]
pods=$("${k[@]}" get pods -l app.kubernetes.io/component=tablet -o name)
[[ -n $pods ]]
printf 'pod\tutc\tfilesystem\tavailable_KiB\tlive_log_bytes\n'
for pod in $pods; do
  printf '%s\t' "${pod#pod/}"
  "${k[@]}" exec "$pod" -- bash -ec '
    set -o pipefail
    cd /tmp/fluss/data
    stamp=$(date -u +%FT%TZ)
    read -r fs free < <(df -Pk . | awk "END {print \$1, \$4}")
    # Retired replica directories awaiting deletion have a suffix after the bucket ID.
    bytes=$(find . -regextype posix-extended -type f \
      -regex "./ops/scale_events-[0-9]+/log-[0-9]+/[^/]+[.]log" -printf "%s\n" |
      awk "{n+=\$1} END {printf \"%.0f\", n}")
    printf "%s\t%s\t%s\t%s\n" "$stamp" "$fs" "$free" "$bytes"
  '
done

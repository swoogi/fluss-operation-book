#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
pod=${2:?Pod 이름}
old_uid=${3:?교체 전 UID}
[[ $pod =~ ^tablet-server-[0-2]$ && $old_uid =~ ^[0-9a-f-]{36}$ ]]
ctx=$(cat "$out/kube-context")
k=(kubectl --context "$ctx" -n fluss-roll --request-timeout=5s)
deadline=$((SECONDS + 180))
while ((SECONDS < deadline)); do
  row=$("${k[@]}" get pod "$pod" --ignore-not-found -o \
    'jsonpath={.metadata.uid}{" "}{.status.conditions[?(@.type=="Ready")].status}')
  printf '%s %s %s\n' "$(date -u '+%FT%TZ')" "$pod" "${row:-absent}"
  if [[ $row =~ ^([0-9a-f-]{36})\ True$ && ${BASH_REMATCH[1]} != "$old_uid" ]]; then
    exit 0
  fi
  sleep 2
done
echo "180초 안에 새 UID와 Ready=True를 확인하지 못했습니다." >&2
exit 1

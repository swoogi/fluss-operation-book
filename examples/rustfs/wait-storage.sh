#!/usr/bin/env bash
# Poll the read-only layout observation after the one-time SQL write.
set -euo pipefail
out=${1:?사용법: wait-storage.sh <실행 기록 디렉터리> [반복 기한(초)]}
seconds=${2:-120}
[[ $seconds =~ ^[1-9][0-9]*$ ]] || { echo '반복 기한은 양의 정수여야 합니다.' >&2; exit 2; }
base=$(cd "$(dirname "$0")" && pwd)
ctx=$(cat "$out/kube-context")
uid=$(cat "$out/namespace-uid")
current=$(kubectl --context "$ctx" get namespace fluss-remote --request-timeout=15s \
  -o jsonpath='{.metadata.uid}')
[[ -n $uid && $uid == "$current" ]] || { echo '실행 기록의 네임스페이스 UID를 확인하세요.' >&2; exit 1; }
deadline=$((SECONDS + seconds))
while (( SECONDS < deadline )); do
  if bash "$base/observe-storage.sh" "$ctx" > "$out/storage.txt" && (( SECONDS <= deadline )); then
    cat "$out/storage.txt"
    exit 0
  fi
  sleep 1
done
echo "반복 기한 ${seconds}초 내에 원격 offset 0과 로컬 사본 정리를 확인하지 못했습니다." >&2
exit 1

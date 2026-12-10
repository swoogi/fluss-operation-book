#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
snapshot=${2:?교체 직전 표본}
target=${3:?서버 ID}
base=$(cd "$(dirname "$0")" && pwd)
ctx=$(cat "$out/kube-context")
k=(kubectl --context "$ctx" -n fluss-roll)
uid=$(cat "$out/namespace-uid")
[[ -n $uid && $uid == "$("${k[@]}" get ns fluss-roll -o jsonpath='{.metadata.uid}')" ]]
python3 "$base/check.py" "$snapshot" "$target"
read -r pod old_uid < <(python3 - "$snapshot" "$target" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    server = json.load(f)["servers"][sys.argv[2]]
print(server["pod"], server["uid"])
PY
)
[[ $pod =~ ^tablet-server-[0-2]$ && $old_uid =~ ^[0-9a-f-]{36}$ ]]
ordinal=${pod##*-}
via=$(((ordinal + 1) % 3))
samples="$out/during-$target.txt"
{
  date -u '+%FT%TZ'
  bash "$base/health.sh" "$ctx" "$via"
} > "$samples" 2>&1
# Start polling from the surviving server before submitting the UID-bound eviction.
bash "$base/sample-health.sh" "$ctx" "$via" >> "$samples" 2>&1 &
sampler=$!
trap 'kill "$sampler" 2>/dev/null || true' EXIT
printf 'eviction_request_utc=%s pod=%s via=tablet-server-%s\n' \
  "$(date -u '+%FT%TZ')" "$pod" "$via"
"${k[@]}" create --raw "/api/v1/namespaces/fluss-roll/pods/$pod/eviction" -f - <<JSON
{"apiVersion":"policy/v1","kind":"Eviction","metadata":{"name":"$pod",
"namespace":"fluss-roll"},"deleteOptions":{"preconditions":{"uid":"$old_uid"}}}
JSON
printf '\n'
bash "$base/wait-pod.sh" "$out" "$pod" "$old_uid" | tee "$out/pod-$target.txt"
wait "$sampler"
trap - EXIT
cat "$samples"

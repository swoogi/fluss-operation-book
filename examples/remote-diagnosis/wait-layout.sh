#!/usr/bin/env bash
# Wait for the remote segments to precede the one remaining local segment.
set -euo pipefail
out=${1:?실행 기록 디렉터리}
ctx=$(cat "$out/kube-context")
uid=$(kubectl --context "$ctx" get ns fluss-remote --request-timeout=15s \
  -o jsonpath='{.metadata.uid}')
[[ -n $uid && $uid == "$(cat "$out/namespace-uid")" ]]
base=$(cd "$(dirname "$0")" && pwd)
end=$((SECONDS + 120))
while ((SECONDS < end)); do
  if bash "$base/../rustfs/observe-storage.sh" "$ctx" > "$out/storage.txt" &&
    python3 - "$out/storage.txt" <<'PY'
from pathlib import Path
import re
import sys

remote, local = Path(sys.argv[1]).read_text().split("local:\n")
offsets = r"/(\d+)\.log$"
remote_starts = {int(s) for s in re.findall(offsets, remote, re.M)}
local_starts = {int(s) for s in re.findall(offsets, local, re.M)}
ready = (
    0 in remote_starts
    and len(local_starts) == 1
    and max(remote_starts) < min(local_starts)
)
sys.exit(0 if ready else 1)
PY
  then
    cat "$out/storage.txt"
    exit 0
  fi
  sleep 2
done
echo "120초 동안 원격 offset 0과 그 뒤에 오는 로컬 세그먼트 하나를 확인하지 못했습니다. $out/storage.txt를 확인하세요." >&2
exit 1

#!/usr/bin/env bash
set -euo pipefail
mode=${1:?사용법: storage-access.sh <offline|online> <run-dir>}
out=${2:?실행 기록 디렉터리 필요}
ctx=$(cat "$out/kube-context")
ns=fluss-remote
k=(kubectl --context "$ctx" -n "$ns" --request-timeout=10s)
expected=$(cat "$out/namespace-uid")
actual=$("${k[@]}" get namespace "$ns" -o jsonpath='{.metadata.uid}')
if [[ -z "$expected" || "$expected" != "$actual" ]]; then
  echo "실행 기록의 네임스페이스 UID가 현재 대상과 다릅니다: $ctx/$ns" >&2
  exit 1
fi
case "$mode" in
  offline)
    "${k[@]}" patch svc rustfs-data --type=merge \
      -p '{"spec":{"selector":{"lab-storage-access":"paused"}}}' ;;
  online)
    "${k[@]}" patch svc rustfs-data --type=merge \
      -p '{"spec":{"selector":{"lab-storage-access":null}}}' ;;
  *) echo 'Choose offline or online' >&2; exit 2 ;;
esac
deadline=$((SECONDS + 40))
while (( SECONDS < deadline )); do
  addresses=$("${k[@]}" get endpointslices -l kubernetes.io/service-name=rustfs-data -o json |
    python3 -c '
import json, sys
for item in json.load(sys.stdin)["items"]:
    for ep in item.get("endpoints") or []:
        if ep.get("conditions", {}).get("ready"):
            print(*ep["addresses"])
')
  if [[ $mode == offline && -z $addresses ]] ||
     [[ $mode == online && -n $addresses ]]; then
    printf 'mode=%s ready_endpoints=%s\n' "$mode" "${addresses:-none}"
    exit 0
  fi
  sleep 1
done
echo "Service endpoint 전환이 40초 내에 완료되지 않았습니다." >&2
exit 1

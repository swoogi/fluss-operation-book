#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
ctx=$(cat "$out/kube-context")
k=(kubectl --context "$ctx" -n fluss-remote --request-timeout=15s)
uid=$("${k[@]}" get namespace fluss-remote -o jsonpath='{.metadata.uid}')
[[ -n $uid && $uid == "$(cat "$out/namespace-uid")" ]]
date -u '+UTC %Y-%m-%dT%H:%M:%SZ'
"${k[@]}" get pods -l 'app=rustfs' -o wide
for service in rustfs rustfs-data; do
  "${k[@]}" get endpointslices -l "kubernetes.io/service-name=$service" -o json |
    python3 -c '
import json, sys
addresses = [address for item in json.load(sys.stdin)["items"]
             for ep in item.get("endpoints") or [] if ep.get("conditions", {}).get("ready")
             for address in ep["addresses"]]
print(sys.argv[1], "ready=" + (",".join(addresses) or "none"))
' "$service"
done
"${k[@]}" exec object-client -- rc ls lab

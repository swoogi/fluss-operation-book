#!/usr/bin/env bash
set -euo pipefail
out=${1:?deploy.sh RUN_DIRECTORY}
base=$(cd "$(dirname "$0")" && pwd)
ctx=$(cat "$out/kube-context")
ns=fluss-outage
k=(kubectl --context "$ctx" -n "$ns")
[[ ! -e "$out/namespace-uid" ]]
uid=$("${k[@]}" create namespace "$ns" -o jsonpath='{.metadata.uid}')
printf '%s\n' "$uid" > "$out/namespace-uid"
pin='{"nodeSelector":{"node-role.kubernetes.io/control-plane":""},"tolerations":[{"key":"node-role.kubernetes.io/control-plane","operator":"Exists","effect":"NoSchedule"}]}'
"${k[@]}" apply -f "$base/../first-deployment/zookeeper.yaml"
patch=$(printf '{"spec":{"template":{"spec":%s}}}' "$pin")
"${k[@]}" patch deployment zk-zookeeper --type=strategic -p "$patch"
"${k[@]}" rollout status deployment/zk-zookeeper --timeout=150s
helm install fluss fluss --repo https://downloads.apache.org/fluss/helm-chart \
  --version 1.0.0 --kube-context "$ctx" --namespace "$ns" \
  -f "$base/../worker-placement/values.yaml" \
  -f "$base/../tablet-pvc/values-pvc.yaml" -f "$base/values.yaml" \
  --wait --timeout 5m
image=${CLIENT_IMAGE:-fluss-ops/flink-sql:2.3.0-fluss-1.0.0}
kubectl set image --local -f "$base/../first-deployment/flink-client.yaml" \
  "flink-client=$image" -o json |
  python3 -c 'import json,sys
pod=json.load(sys.stdin)
pod["spec"].update(json.loads(sys.argv[1]))
print(json.dumps(pod))' "$pin" | "${k[@]}" apply -f -
"${k[@]}" wait --for=condition=Ready pod/flink-client --timeout=150s

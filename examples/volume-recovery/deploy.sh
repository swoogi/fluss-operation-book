#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
base=$(cd "$(dirname "$0")" && pwd)
ctx=$(cat "$out/kube-context")
ns=fluss-volume
k=(kubectl --context "$ctx" -n "$ns")
[[ ! -e $out/namespace-uid ]]
uid=$("${k[@]}" create ns "$ns" -o jsonpath='{.metadata.uid}')
printf '%s\n' "$uid" > "$out/namespace-uid"
"${k[@]}" apply -f "$base/../first-deployment/zookeeper.yaml"
"${k[@]}" rollout status deployment/zk-zookeeper --timeout=150s
helm install fluss fluss --repo https://downloads.apache.org/fluss/helm-chart \
  --version 1.0.0 --kube-context "$ctx" --namespace "$ns" \
  -f "$base/../worker-placement/values.yaml" \
  -f "$base/../tablet-pvc/values-pvc.yaml" -f "$base/values.yaml" \
  --wait --timeout 5m
image=${CLIENT_IMAGE:-fluss-ops/flink-sql:2.3.0-fluss-1.0.0}
kubectl set image --local -f "$base/../first-deployment/flink-client.yaml" \
  "flink-client=$image" -o yaml | "${k[@]}" apply -f -
"${k[@]}" wait --for=condition=Ready pod/flink-client --timeout=180s

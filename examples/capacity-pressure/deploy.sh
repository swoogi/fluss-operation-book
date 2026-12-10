#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
base=$(cd "$(dirname "$0")" && pwd)
lab=$(cat "$out/kind-name")
[[ $lab =~ ^fluss-capacity-[a-z0-9-]+$ ]]
export KUBECONFIG="$out/kubeconfig"
ctx=kind-$lab
ns=fluss-capacity
k=(kubectl --context "$ctx" -n "$ns")
[[ $(kubectl --context "$ctx" get ns kube-system -o jsonpath='{.metadata.uid}') == "$(cat "$out/cluster-uid")" ]]
[[ ! -e $out/namespace-uid ]]
"${k[@]}" create ns "$ns" -o jsonpath='{.metadata.uid}' > "$out/namespace-uid"
"${k[@]}" apply -f "$base/../first-deployment/zookeeper.yaml"
"${k[@]}" rollout status deployment/zk-zookeeper --timeout=150s
helm install fluss fluss --repo https://downloads.apache.org/fluss/helm-chart \
  --version 1.0.0 --kube-context "$ctx" -n "$ns" \
  -f "$base/../worker-placement/values.yaml" -f "$base/values.yaml" \
  --wait --timeout 5m
image=${CLIENT_IMAGE:-fluss-ops/flink-sql:2.3.0-fluss-1.0.0}
kubectl set image --local -f "$base/../first-deployment/flink-client.yaml" \
  "flink-client=$image" -o yaml | "${k[@]}" apply -f -
"${k[@]}" wait --for=condition=Ready pod/flink-client --timeout=150s

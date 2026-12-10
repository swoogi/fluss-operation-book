#!/usr/bin/env bash
set -euo pipefail
ctx=${1:?setup.sh CONTEXT RUN_DIRECTORY}
out=${2:?빈 실행 기록 디렉터리 지정}
base=$(cd "$(dirname "$0")" && pwd)
ns=fluss-config
k=(kubectl --context "$ctx" -n "$ns")
[[ -d $out && ! -e $out/namespace-uid && ! -e $out/kube-context ]]
printf '%s\n' "$ctx" > "$out/kube-context"
"${k[@]}" create namespace "$ns" -o jsonpath='{.metadata.uid}' > "$out/namespace-uid"
"${k[@]}" apply -f "$base/../first-deployment/zookeeper.yaml"
"${k[@]}" rollout status deployment/zk-zookeeper --timeout=150s
helm install fluss fluss --repo https://downloads.apache.org/fluss/helm-chart \
  --version 1.0.0 --kube-context "$ctx" --namespace "$ns" \
  -f "$base/../helm/values-small.yaml" -f "$base/../tablet-pvc/values-pvc.yaml" \
  -f "$base/one.yaml" --wait --timeout 4m
client_image=${CLIENT_IMAGE:-fluss-ops/flink-sql:2.3.0-fluss-1.0.0}
kubectl set image --local -f "$base/../first-deployment/flink-client.yaml" \
  "flink-client=$client_image" -o yaml | "${k[@]}" apply -f -
"${k[@]}" wait --for=condition=Ready pod/flink-client --timeout=120s
"${k[@]}" get sts,pods -o wide

#!/usr/bin/env bash
set -euo pipefail
ctx=${1:?setup.sh KUBE_CONTEXT EMPTY_RUN_DIRECTORY}
out=${2:?빈 실행 기록 디렉터리가 필요합니다}
base=$(cd "$(dirname "$0")" && pwd)
[[ -d $out && ! -e $out/kube-context && ! -e $out/namespace-uid ]]
ns=fluss-access
k=(kubectl --context "$ctx" -n "$ns")
printf '%s\n' "$ctx" > "$out/kube-context"
"${k[@]}" create namespace "$ns" -o jsonpath='{.metadata.uid}' > "$out/namespace-uid"
python3 "$base/make-secrets.py" | "${k[@]}" create -f -
"${k[@]}" apply -f "$base/../first-deployment/zookeeper.yaml"
"${k[@]}" rollout status deploy/zk-zookeeper --timeout=150s
if [[ -n ${FLUSS_CHART_PACKAGE:-} ]]; then
  chart=("$FLUSS_CHART_PACKAGE")
else
  chart=(fluss --repo https://downloads.apache.org/fluss/helm-chart --version 1.0.0)
fi
domain=${3:-cluster.local}
domain_args=(--post-renderer "$base/../first-deployment/cluster-domain.sh"
  --post-renderer-args "$ns" --post-renderer-args "$domain")
helm install fluss "${chart[@]}" --kube-context "$ctx" -n "$ns" \
  -f "$base/../helm/values-small.yaml" -f "$base/values.yaml" "${domain_args[@]}" --wait --timeout 4m
image=${CLIENT_IMAGE:-fluss-ops/flink-sql:2.3.0-fluss-1.0.0}
for identity in admin reader invalid; do
  sed "s/IDENTITY/$identity/g" "$base/client.yaml.in" |
    kubectl set image --local -f - "sql=$image" -o yaml |
    "${k[@]}" create -f -
done
"${k[@]}" wait --for=condition=Ready pod/client-admin pod/client-reader pod/client-invalid --timeout=150s

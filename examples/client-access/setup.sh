#!/usr/bin/env bash
set -euo pipefail
ctx=${1:?setup.sh KUBE_CONTEXT EMPTY_RUN_DIRECTORY [CLUSTER_DOMAIN]}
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
domain=${3:-}
if [[ -z $domain ]]; then
  domain=$("${k[@]}" exec deploy/zk-zookeeper --request-timeout=15s -- cat /etc/resolv.conf |
    awk -v prefix="$ns.svc." '$1 == "search" {
      for (i = 2; i <= NF; i++) {
        if (index($i, prefix) == 1) {
          print substr($i, length(prefix) + 1)
          exit
        }
      }
    }')
  [[ -n $domain ]] || { echo 'ZooKeeper Pod의 DNS 검색 목록에서 클러스터 도메인을 찾지 못했습니다.' >&2; exit 1; }
fi
printf 'cluster_dns_domain=%s\n' "$domain"
if [[ -n ${FLUSS_CHART_PACKAGE:-} ]]; then
  chart=("$FLUSS_CHART_PACKAGE")
else
  chart=(fluss --repo https://downloads.apache.org/fluss/helm-chart --version 1.0.0)
fi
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

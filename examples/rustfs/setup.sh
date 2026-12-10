#!/usr/bin/env bash
set -euo pipefail
ctx=${1:?사용법: setup.sh <kubectl-context> <empty-run-dir>}
out=${2:?실행 기록 디렉터리 필요}
base=$(cd "$(dirname "$0")" && pwd)
ns=fluss-remote
k=(kubectl --context "$ctx" -n "$ns")
[[ -d $out && ! -e $out/namespace-uid && ! -e $out/kube-context ]]
printf '%s\n' "$ctx" > "$out/kube-context"
"${k[@]}" create namespace "$ns" -o jsonpath='{.metadata.uid}' > "$out/namespace-uid"
python3 -c 'import secrets, sys; sys.stdout.write(secrets.token_hex(24))' |
  "${k[@]}" create secret generic rustfs-auth --from-literal=access-key=rustfsadmin \
    --from-file=secret-key=/dev/stdin
"${k[@]}" apply -f "$base/../first-deployment/zookeeper.yaml" -f "$base/rustfs.yaml"
"${k[@]}" rollout status deployment/zk-zookeeper --timeout=180s
"${k[@]}" rollout status deployment/rustfs --timeout=240s
"${k[@]}" wait --for=condition=Ready pod/object-client --timeout=120s
# shellcheck disable=SC2016 # Resolve credentials inside the tool Pod.
"${k[@]}" exec object-client -- sh -ec '
  rc alias set lab http://rustfs:9000 "$ACCESS" "$SECRET" >/dev/null
  rc mb --ignore-existing lab/fluss
'
if [[ -n ${FLUSS_CHART_PACKAGE:-} ]]; then
  chart_args=("$FLUSS_CHART_PACKAGE")
else
  chart_args=(fluss --repo https://downloads.apache.org/fluss/helm-chart --version 1.0.0)
fi
domain=${3:-cluster.local}
domain_args=(--post-renderer "$base/../first-deployment/cluster-domain.sh"
  --post-renderer-args "$ns" --post-renderer-args "$domain")
helm install fluss "${chart_args[@]}" --kube-context "$ctx" --namespace "$ns" \
  -f "$base/values.yaml" "${domain_args[@]}" --wait --timeout 4m
"${k[@]}" get sts,pod,svc,pvc | tee "$out/deployment.txt"

#!/usr/bin/env bash
set -euo pipefail
op=${1:?deploy.sh install/expand RUN_DIRECTORY}
out=${2:?실행 기록 경로}
base=$(cd "$(dirname "$0")" && pwd)
ctx=$(cat "$out/kube-context")
ns=fluss-scale
k=(kubectl --context "$ctx" -n "$ns")
case "$op" in
  install)
    [[ ! -e $out/namespace-uid ]]
    uid=$("${k[@]}" create ns "$ns" -o jsonpath='{.metadata.uid}')
    printf '%s\n' "$uid" > "$out/namespace-uid"
    "${k[@]}" apply -f "$base/../first-deployment/zookeeper.yaml"
    "${k[@]}" rollout status deployment/zk-zookeeper --timeout=150s
    replicas=2
    ;;
  expand)
    uid=$(cat "$out/namespace-uid")
    current=$("${k[@]}" get ns "$ns" -o jsonpath='{.metadata.uid}')
    [[ -n $uid && $uid == "$current" ]]
    expected=${3:-2}
    [[ $expected =~ ^[1-9][0-9]*$ ]] || { echo '현재 서버 수를 양의 정수로 지정하세요.' >&2; exit 2; }
    actual=$("${k[@]}" get statefulset tablet-server -o jsonpath='{.spec.replicas}')
    if [[ $actual != "$expected" ]]; then
      echo "예상한 TabletServer는 ${expected}대, 현재는 ${actual}대입니다. 배치를 확인하세요." >&2
      exit 1
    fi
    op=upgrade
    replicas=$((expected + 1))
    ;;
  *) exit 2 ;;
esac
helm "$op" fluss fluss --repo https://downloads.apache.org/fluss/helm-chart \
  --version 1.0.0 --kube-context "$ctx" --namespace "$ns" \
  -f "$base/../worker-placement/values.yaml" \
  -f "$base/../tablet-pvc/values-pvc.yaml" \
  --set "tablet.numberOfReplicas=$replicas" --wait --timeout 5m
if [[ $op == install ]]; then
  image=${CLIENT_IMAGE:-fluss-ops/flink-sql:2.3.0-fluss-1.0.0}
  kubectl set image --local -f "$base/../first-deployment/flink-client.yaml" \
    "flink-client=$image" -o yaml | "${k[@]}" apply -f -
  "${k[@]}" wait --for=condition=Ready pod/flink-client --timeout=180s
fi

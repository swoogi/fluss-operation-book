#!/usr/bin/env bash
set -euo pipefail

run_dir=${1:?사용법: bash cleanup.sh <실행 기록 디렉터리>}
context=$(cat "$run_dir/kube-context")
uid=$(cat "$run_dir/namespace-uid")
if [[ -z $context || ! $uid =~ ^[0-9a-fA-F-]{36}$ ]]; then
  echo "실습을 시작한 컨텍스트와 네임스페이스 UID를 확인하세요." >&2
  exit 1
fi

ns=fluss-scale
current=$(kubectl --context "$context" get namespace "$ns" --ignore-not-found \
  -o jsonpath='{.metadata.uid}')
if [[ -z $current ]]; then
  echo "$ns 네임스페이스 정리 완료"
  exit 0
fi
if [[ $current != "$uid" ]]; then
  echo "기록한 UID가 현재 $ns 네임스페이스와 다릅니다." >&2
  exit 1
fi

options='{"kind":"DeleteOptions","apiVersion":"v1","preconditions":{"uid":"%s"}}'
printf "$options" "$uid" |
  kubectl --context "$context" delete --raw "/api/v1/namespaces/$ns" \
    -f - >/dev/null
kubectl --context "$context" wait --for=delete "namespace/$ns" --timeout=180s
echo "$ns 네임스페이스 정리 완료"

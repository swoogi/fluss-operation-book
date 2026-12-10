#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
base=$(cd "$(dirname "$0")" && pwd)
lab=$(cat "$out/kind-name")
[[ $lab =~ ^fluss-capacity-[a-z0-9-]+$ ]]
k=(kubectl --kubeconfig "$out/kubeconfig" --context "kind-$lab")
ns=fluss-capacity
if [[ -e $out/cleanup.done ]]; then
  nodes=$(docker ps -aq --filter "label=io.x-k8s.kind.cluster=$lab")
  if [[ -z $nodes ]]; then
    echo "전용 클러스터 정리 완료"
    exit 0
  fi
fi
if [[ -d $out/kind-identity ]]; then
  bash "$base/../kind/owned-nodes.sh" check "$out" "$lab"
  if [[ ! -s $out/cluster-uid ]]; then
    # node-volumes.sh persists this UID before it creates the first backing file.
    status=$(cat "$out/kind-identity/create-status")
    [[ $status =~ ^[0-9]+$ ]] || exit 1
    if [[ $status == 0 ]]; then
      ns_uid=$("${k[@]}" get ns "$ns" --ignore-not-found -o jsonpath='{.metadata.uid}')
      pvs=$("${k[@]}" get pv -o name)
      if [[ -n $ns_uid || -n $pvs ]]; then
        echo "초기화 전 정리에서 네임스페이스 또는 PV를 발견했습니다." >&2; exit 1
      fi
    fi
    bash "$base/../kind/owned-nodes.sh" delete "$out" "$lab"
    date -u > "$out/cleanup.done"
    exit 0
  fi
fi
current=$("${k[@]}" get namespace "$ns" --ignore-not-found -o jsonpath='{.metadata.uid}')
if [[ -n $current ]]; then
  uid=$(cat "$out/namespace-uid")
  [[ $uid =~ ^[0-9a-f-]{36}$ && $uid == "$current" ]]
  printf '{"kind":"DeleteOptions","apiVersion":"v1","preconditions":{"uid":"%s"}}' "$uid" |
    "${k[@]}" delete --raw "/api/v1/namespaces/$ns" -f - >/dev/null
  "${k[@]}" wait --for=delete "namespace/$ns" --timeout=180s
fi
pvs=$("${k[@]}" get pv -o name)
if [[ -n $pvs ]]; then
  while IFS= read -r pv; do
    found=$("${k[@]}" get "$pv" --ignore-not-found -o name)
    [[ -z $found ]] ||
      "${k[@]}" wait --for=delete "$pv" --timeout=90s
  done <<< "$pvs"
fi
if [[ -s $out/cluster-uid ]]; then
  bash "$base/node-volumes.sh" "$out" release
else
  # No ownership record means this script did not initialize a filesystem.
  echo "볼륨 초기화 앞단의 실패입니다. kind 목록에서 전용 이름을 확인하세요." >&2
  exit 1
fi
if [[ -d $out/kind-identity ]]; then
  bash "$base/../kind/owned-nodes.sh" delete "$out" "$lab"
else
  # Older initialized runs were checked against their saved API UID and worker IDs above.
  kind delete cluster --name "$lab" --kubeconfig "$out/kubeconfig"
fi
date -u > "$out/cleanup.done"

#!/usr/bin/env bash
# Match the run's Docker engine and Kubernetes API before deleting its kind cluster.
set -euo pipefail
action=${1:?record, check 또는 delete}
out=${2:?실행 기록 디렉터리}
chapter=${3:?outage, diag 또는 volume}
case $chapter in
  outage) cleaner=worker-outage ;;
  diag) cleaner=rustfs ;;
  volume) cleaner=volume-recovery ;;
  *) exit 2 ;;
esac
export KIND_EXPERIMENTAL_PROVIDER=docker
export KUBECONFIG="$out/kubeconfig"
base=$(cd "$(dirname "$0")/.." && pwd)
ctx=$(kubectl --kubeconfig "$KUBECONFIG" config current-context)
lab=${ctx#kind-}
[[ $ctx == kind-"$lab" && $lab =~ ^fluss-${chapter}-[a-z0-9-]+$ ]]
engine=$(docker info --format '{{.ID}}')
[[ -n $engine ]]
query=(get namespace kube-system --request-timeout=15s -o 'jsonpath={.metadata.uid}')
uid=$(kubectl --context "$ctx" "${query[@]}")
direct=$(kind get kubeconfig --name "$lab" |
  kubectl --kubeconfig=/dev/stdin "${query[@]}")
[[ -n $uid && $uid == "$direct" ]] || { echo "kind와 API의 UID 불일치" >&2; exit 1; }
if [[ $action == record ]]; then
  set -C
  docker context show > "$out/docker-context"
  printf '%s\n' "$engine" > "$out/docker-engine-id"
  printf '%s\n' "$uid" > "$out/kind-cluster-uid"
  exit
fi
if [[ $(cat "$out/docker-engine-id") != "$engine" ||
      $(cat "$out/kind-cluster-uid") != "$uid" ||
      $(cat "$out/kube-context") != "$ctx" ]]; then
  echo "시작할 때 기록한 Docker 엔진·클러스터와 다릅니다." >&2
  exit 1
fi
case $action in
  check) printf '%s\n' "$ctx" ;;
  delete)
    bash "$base/$cleaner/cleanup.sh" "$out"
    bash "$0" check "$out" "$chapter"
    kind delete cluster --name "$lab" --kubeconfig "$KUBECONFIG"
    ;;
  *) exit 2 ;;
esac

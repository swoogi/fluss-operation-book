#!/usr/bin/env bash
set -euo pipefail
out=${1:?prepare-kind.sh RUN_DIRECTORY CLIENT_IMAGE}
image=${2:?SQL client image required}
base=$(cd "$(dirname "$0")/.." && pwd)
export KUBECONFIG="$out/kubeconfig" KIND_EXPERIMENTAL_PROVIDER=docker
if [[ -s $out/kind-cluster-uid ]]; then
  bash "$base/kind/dedicated.sh" check "$out" outage
else
  [[ -d $out && -z $(ls -A "$out") ]] || { echo "새 실행 디렉터리가 필요합니다: $out" >&2; exit 1; }
  lab="fluss-outage-$(date +%Y%m%d%H%M%S)-$$"
  printf '%s\n' "$lab" > "$out/kind-name"
  printf 'kind-%s\n' "$lab" > "$out/kube-context"
  kind create cluster --name "$lab" --config "$base/kind/multi-worker.yaml" \
    --image kindest/node:v1.36.4 --kubeconfig "$KUBECONFIG" --wait 180s
  bash "$base/kind/dedicated.sh" record "$out" outage
fi
ctx=$(cat "$out/kube-context")
kubectl --context "$ctx" get nodes -o wide
bash "$base/kind/prepare-images.sh" "$ctx" "$image" control-plane

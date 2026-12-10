#!/usr/bin/env bash
set -euo pipefail
ctx=${1:?usage: load-image.sh KIND_CONTEXT IMAGE}
image=${2:?image tag required}
[[ $ctx == kind-?* ]] || { echo "kind 컨텍스트 이름을 확인하세요: $ctx" >&2; exit 1; }
lab=${ctx#kind-}
uid=$(kubectl --context "$ctx" get namespace kube-system -o jsonpath='{.metadata.uid}')
engine_uid=$(kind get kubeconfig --name "$lab" |
  kubectl --kubeconfig /dev/stdin get namespace kube-system -o jsonpath='{.metadata.uid}')
[[ -n $uid && $uid == "$engine_uid" ]] ||
  { echo "현재 Docker 엔진의 kind와 Kubernetes 컨텍스트가 다릅니다." >&2; exit 1; }
arch=$(kubectl --context "$ctx" get nodes -o jsonpath='{.items[0].status.nodeInfo.architecture}')
archive=$(mktemp -d)
printf '전송 파일: %s/client.tar\n' "$archive" >&2
docker save --platform "linux/$arch" "$image" -o "$archive/client.tar"
kind load image-archive "$archive/client.tar" --name "$lab"
rm "$archive/client.tar"
rmdir "$archive"

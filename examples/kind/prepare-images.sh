#!/usr/bin/env bash
# Prepare Fluss and ZooKeeper on every kind node, and the SQL client where needed.
set -euo pipefail
ctx=${1:?prepare-images.sh KIND_CONTEXT CLIENT_IMAGE [all|control-plane]}
client=${2:?SQL client image required}
placement=${3:-all}
[[ $ctx == kind-?* ]] || { echo "kind 컨텍스트를 지정하세요." >&2; exit 1; }
lab=${ctx#kind-}
case "$placement" in all|control-plane) ;; *) exit 2 ;; esac
export KIND_EXPERIMENTAL_PROVIDER=docker
uid_args=(get ns kube-system -o 'jsonpath={.metadata.uid}' --request-timeout=15s)
uid=$(kubectl --context "$ctx" "${uid_args[@]}")
direct=$(kind get kubeconfig --name "$lab" | kubectl --kubeconfig=/dev/stdin "${uid_args[@]}")
[[ -n $uid && $uid == "$direct" ]] || { echo "컨텍스트와 kind 클러스터가 다릅니다." >&2; exit 1; }
arch=$(kubectl --context "$ctx" get nodes -o 'jsonpath={.items[0].status.nodeInfo.architecture}')
platform=linux/${arch:?노드 아키텍처를 확인하세요}
first=$(cd "$(dirname "$0")/../first-deployment" && pwd)
work=$(mktemp -d)
trap 'rm -f "$work/images.tar"; rmdir "$work"' EXIT
servers=(apache/fluss:1.0.0 zookeeper:3.9.2)
for image in "${servers[@]}"; do docker pull --platform "$platform" "$image"; done
docker buildx build --platform "$platform" --load -t "$client" -f "$first/Dockerfile.flink" "$first"
if [[ $placement == all ]]; then
  docker image save --platform "$platform" -o "$work/images.tar" "${servers[@]}" "$client"
  kind load image-archive --name "$lab" "$work/images.tar"
else
  docker image save --platform "$platform" -o "$work/images.tar" "${servers[@]}"
  kind load image-archive --name "$lab" "$work/images.tar"
  docker image save --platform "$platform" -o "$work/images.tar" "$client"
  kind load image-archive --name "$lab" --nodes "$lab-control-plane" "$work/images.tar"
fi
printf '이미지 준비 완료: %s, %s, SQL Client=%s (%s)\n' "$ctx" "$platform" "$client" "$placement"

#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 3 || -z ${1:-} || -z ${2:-} || -z ${3:-} ]]; then
  echo "usage: bash inspect-replica-volume.sh CONTEXT NAMESPACE POD" >&2
  exit 2
fi
ctx=$1
ns=$2
pod=$3
k() { kubectl --context "$ctx" "$@"; }

node=$(k -n "$ns" get pod "$pod" -o jsonpath='{.spec.nodeName}')
volume='{.spec.volumes[?(@.name=="data")].persistentVolumeClaim.claimName}'
claim=$(k -n "$ns" get pod "$pod" -o "jsonpath=$volume")
if [[ -z $node ]]; then
  echo "Pod is not scheduled: $ns/$pod" >&2
  exit 1
fi
if [[ -z $claim ]]; then
  source='{.spec.volumes[?(@.name=="data")].emptyDir}'
  empty_dir=$(k -n "$ns" get pod "$pod" -o "jsonpath=$source")
  if [[ -n $empty_dir ]]; then
    k get node "$node" -L topology.kubernetes.io/zone
    printf 'pod=%s volume=data type=emptyDir\n' "$pod"
    exit 0
  fi
  echo "No PVC or emptyDir volume named data: $ns/$pod" >&2
  exit 1
fi
pv=$(k -n "$ns" get pvc "$claim" -o jsonpath='{.spec.volumeName}')
if [[ -z $pv ]]; then
  echo "PVC has no bound volume: $ns/$claim" >&2
  exit 1
fi
class=$(k get pv "$pv" -o jsonpath='{.spec.storageClassName}')
k get node "$node" -L topology.kubernetes.io/zone
printf 'pod=%s claim=%s pv=%s class=%s\n' "$pod" "$claim" "$pv" "${class:-<none>}"
k get pv "$pv" -o jsonpath='{.spec.nodeAffinity}{"\n"}'
if [[ -n $class ]]; then
  fields='DRIVER:.provisioner,MODE:.volumeBindingMode'
  k get storageclass "$class" -o "custom-columns=$fields"
else
  k describe pv "$pv"
fi

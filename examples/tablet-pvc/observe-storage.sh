#!/usr/bin/env bash
set -euo pipefail

context=${1:?사용법: bash observe-storage.sh <Kubernetes 컨텍스트>}
ns=fluss-pvc
pod=tablet-server-0
k() { kubectl --context "$context" -n "$ns" "$@"; }

# Pod가 실제로 사용하는 data 볼륨에서 PVC 이름을 읽고, 바인딩된 PV까지 따라간다.
claim=$(k get pod "$pod" -o jsonpath='{.spec.volumes[?(@.name=="data")].persistentVolumeClaim.claimName}')
[[ -n $claim ]] || { echo "data 볼륨에 연결된 PVC가 없습니다." >&2; exit 1; }
pv=$(k get pvc "$claim" -o jsonpath='{.spec.volumeName}')
[[ -n $pv ]] || { echo "PVC에 연결된 PV가 없습니다." >&2; exit 1; }

k get pod "$pod" -o jsonpath='{"pod="}{.metadata.name}{"\npod_uid="}{.metadata.uid}{"\nnode="}{.spec.nodeName}{"\nmount="}{.spec.containers[?(@.name=="fluss-tablet")].volumeMounts[?(@.name=="data")].mountPath}{"\n"}'
k get pvc "$claim" -o jsonpath='{"claim="}{.metadata.name}{"\nclaim_uid="}{.metadata.uid}{"\nclaim_phase="}{.status.phase}{"\ncapacity="}{.status.capacity.storage}{"\nclass="}{.spec.storageClassName}{"\n"}'
kubectl --context "$context" get pv "$pv" -o jsonpath='{"pv="}{.metadata.name}{"\npv_uid="}{.metadata.uid}{"\nclaim_ref_uid="}{.spec.claimRef.uid}{"\nreclaim_policy="}{.spec.persistentVolumeReclaimPolicy}{"\n"}'

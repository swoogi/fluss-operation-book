#!/usr/bin/env bash
set -euo pipefail
out=${1:?change.sh RUN_DIRECTORY stage-three/restart/rollback}
action=${2:?단계 지정}
source "$(dirname "$0")/context.sh"
case "$action" in
  stage-three)
    helm upgrade fluss fluss --repo https://downloads.apache.org/fluss/helm-chart \
      --version 1.0.0 --kube-context "$ctx" -n "$ns" \
      -f "$base/../helm/values-small.yaml" -f "$base/../tablet-pvc/values-pvc.yaml" \
      -f "$base/three.yaml" --wait --timeout 4m ;;
  restart)
    # Restart only the process that supplies defaults when creating a table.
    "${k[@]}" rollout restart statefulset/coordinator-server
    kubectl --context "$ctx" -n "$ns" rollout status \
      statefulset/coordinator-server --timeout=180s ;;
  rollback)
    helm rollback fluss 1 --kube-context "$ctx" -n "$ns" --wait --timeout 4m ;;
  *) exit 2 ;;
esac

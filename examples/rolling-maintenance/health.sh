#!/usr/bin/env bash
set -euo pipefail
ctx=${1:?컨텍스트}
via=${2:-0}
[[ $via =~ ^[0-2]$ ]]
# FLUSS_HOME and the jar glob are evaluated inside the server container.
# shellcheck disable=SC2016
kubectl --context "$ctx" -n fluss-roll exec coordinator-server-0 -- bash -ec '
  jars=("$FLUSS_HOME"/lib/fluss-server*.jar)
  exec java -Xmx64m -cp "${jars[0]}" \
    org.apache.fluss.server.tools.ClusterHealthReadinessCheck \
    --host "$1" --port 9124 --timeoutMs 5000' bash "tablet-server-$via.tablet-server-hs"

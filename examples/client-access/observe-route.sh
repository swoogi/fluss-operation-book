#!/usr/bin/env bash
set -euo pipefail
ctx=${1:?observe-route.sh KUBE_CONTEXT}
ns=fluss-access
k=(kubectl --context "$ctx" -n "$ns" --request-timeout=12s)
"${k[@]}" get svc coordinator-server-hs tablet-server-hs
"${k[@]}" get endpointslices -l kubernetes.io/service-name=coordinator-server-hs
"${k[@]}" get endpointslices -l kubernetes.io/service-name=tablet-server-hs
advertised=$("${k[@]}" exec tablet-server-0 -- \
  sed -n 's/^advertised.listeners: CLIENT:\/\///p' /opt/fluss/conf/server.yaml)
[[ $advertised == *:9124 ]] || { echo 'Expected a CLIENT endpoint on port 9124' >&2; exit 1; }
printf 'advertised=%s\n' "$advertised"
# shellcheck disable=SC2016 # DNS resolution and TCP opens take place inside the reader.
"${k[@]}" exec client-reader -- bash -euc '
  set -o pipefail
  for host in coordinator-server-hs "$1"; do
    getent ahostsv4 "$host" | awk "NR==1"
    timeout 5 bash -c "exec 3<>/dev/tcp/\$1/9124" _ "$host"
    printf "tcp/%s:9124=open\n" "$host"
  done' _ "${advertised%:*}"

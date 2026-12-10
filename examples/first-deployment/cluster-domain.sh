#!/usr/bin/env bash
# Helm 3 post-renderer for the Fluss 1.0.0 chart and this lab's ZooKeeper.
set -eu
ns=${1:?usage: cluster-domain.sh NAMESPACE CLUSTER_DOMAIN}
domain=${2:?cluster DNS domain required}
label='[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?'
if [[ ${#domain} -gt 253 || ! $domain =~ ^$label(\.$label)*$ ]]; then
  echo "Invalid cluster DNS domain: $domain" >&2
  exit 1
fi
awk -v domain="$domain" -v ns="$ns" '
  $1 == "zookeeper.address:" && $2 == "zk-zookeeper." ns ".svc.cluster.local:2181" {
    sub(/\.svc\.cluster\.local:2181$/, ".svc." domain ":2181")
  }
  /ADVERTISED_LISTENERS="CLIENT:\/\/\$\{POD_NAME\}\.(coordinator|tablet)-server-hs\.\$\{POD_NAMESPACE\}\.svc\.cluster\.local:/ {
    sub(/\.svc\.cluster\.local:/, ".svc." domain ":")
    listeners++
  }
  {print}
  END {
    if (listeners != 2) {
      print "Expected both Fluss 1.0.0 advertised listeners" > "/dev/stderr"
      exit 1
    }
  }
'

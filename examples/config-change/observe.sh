#!/usr/bin/env bash
set -euo pipefail
out=${1:?observe.sh RUN_DIRECTORY [TABLE ...]}
shift
source "$(dirname "$0")/context.sh"
date -u '+UTC %Y-%m-%dT%H:%M:%SZ'
helm history fluss --kube-context "$ctx" -n "$ns" --max 1
"${k[@]}" get cm fluss-conf-file -o jsonpath='{.data.server\.yaml}' |
  grep '^default.bucket.number:'
"${k[@]}" get pod -l app.kubernetes.io/instance=fluss \
  -o 'custom-columns=POD:.metadata.name,UID:.metadata.uid,STARTED:.status.containerStatuses[0].state.running.startedAt,RESTARTS:.status.containerStatuses[0].restartCount'
for table in "$@"; do
  case "$table" in original_events|pending_events|changed_events|restored_events) ;;
    *) exit 2 ;;
  esac
  "${k[@]}" exec deployment/zk-zookeeper -- zkCli.sh -server localhost:2181 \
    get "/fluss/metadata/databases/ops/tables/$table" 2>/dev/null |
    python3 -c '
import json, sys
record = next(json.loads(line) for line in sys.stdin if line.startswith("{"))
print("{} table_id={} buckets={}".format(
    sys.argv[1], record["table_id"], record["bucket_count"]))
' "$table"
done

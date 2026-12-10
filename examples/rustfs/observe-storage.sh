#!/usr/bin/env bash
set -euo pipefail
context=${1:?사용법: observe-storage.sh <kubectl-context>}
k=(kubectl --context "$context" -n fluss-remote --request-timeout=15s)
# The Fluss server stores this table's local bucket under its numeric table ID.
# shellcheck disable=SC2016 # Expand the positional parameters inside the Pod.
local_dir=$("${k[@]}" exec tablet-server-0 -- sh -ec '
  set -- /tmp/fluss/data/ops/probe_archive-*/log-0
  test "$#" -eq 1
  test -d "$1"
  printf "%s" "$1"
')
table_name=$(basename "$(dirname "$local_dir")")
objects=$("${k[@]}" exec object-client -- rc object ls --recursive --json \
  "lab/fluss/remote-data/log/ops/$table_name/0")
remote_paths=$(python3 -c '
import json, sys
listing = json.load(sys.stdin)
if listing.get("truncated"): sys.exit("truncated S3 listing")
for obj in listing["items"]:
    if obj["key"].endswith(".log"): print(obj["key"])
' <<< "$objects")
local_paths=$("${k[@]}" exec tablet-server-0 -- find "$local_dir" -name '*.log' -type f)
printf 'table=%s bucket=0\nremote:\n%s\nlocal:\n%s\n' "$table_name" "$remote_paths" "$local_paths"
if grep -Eq '/0{20}\.log$' <<< "$remote_paths" &&
   [[ -n "$local_paths" ]] && ! grep -Eq '/0{20}\.log$' <<< "$local_paths"; then
  echo 'remote_offset_zero=yes local_offset_zero=no'
else
  echo 'tiering condition pending' >&2
  exit 1
fi

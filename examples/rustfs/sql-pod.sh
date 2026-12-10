#!/usr/bin/env bash
set -euo pipefail
# Run each SQL session in a fresh Pod without any shared download directory.
ctx=${1:?사용법: sql-pod.sh <context> <write|healthy|offline|recovered> <run-dir>}
phase=${2:?SQL 단계 필요}
out=${3:?실행 기록 디렉터리 필요}
image=${REMOTE_SQL_IMAGE:-fluss-ops/remote-sql:2.3.0-fluss-1.0.0}
ns=fluss-remote
base=$(cd "$(dirname "$0")" && pwd)
case "$phase" in
  write) sql="$base/sql/write.sql"; seconds=240 ;;
  healthy|recovered) sql="$base/sql/read.sql"; seconds=140 ;;
  offline) sql="$base/sql/read.sql"; seconds=100 ;;
  *) echo "Unknown phase $phase" >&2; exit 2 ;;
esac
k=(kubectl --context "$ctx" -n "$ns")
if [[ "$(cat "$out/kube-context")" != "$ctx" ||
      "$(cat "$out/namespace-uid")" != "$("${k[@]}" get ns "$ns" -o jsonpath='{.metadata.uid}')" ]]; then
  echo '실행 기록과 네임스페이스가 일치하는지 확인하세요.' >&2; exit 1
fi
mkdir "$out/$phase"
pod="sql-$phase"
"${k[@]}" run "$pod" --image="$image" --image-pull-policy=IfNotPresent \
  --restart=Never --command -- sleep infinity
"${k[@]}" wait --for=condition=Ready "pod/$pod" --timeout=150s
"${k[@]}" get "pod/$pod" -o jsonpath='{.metadata.uid}{"\n"}' > "$out/$phase/pod-uid"
client_env=(env)
if [[ $phase != write ]]; then
  "${k[@]}" exec "$pod" -- mkdir -p /tmp/probe-hadoop
  "${k[@]}" exec -i "$pod" -- sh -c 'cat > /tmp/probe-hadoop/core-site.xml' < "$base/reader-core-site.xml"
  "${k[@]}" exec "$pod" -- sed -i 's/^appender.file.append = false/appender.file.append = true/' /opt/flink/conf/log4j-cli.properties
  client_env+=(HADOOP_CONF_DIR=/tmp/probe-hadoop)
fi
sql_rc=0
"${k[@]}" exec -i "$pod" -- timeout --kill-after=5s "${seconds}s" \
  "${client_env[@]}" /opt/flink/bin/sql-client.sh -f /dev/stdin < "$sql" > "$out/$phase/sql.log" 2>&1 &
query_pid=$!
if [[ $phase == offline ]]; then
  while kill -0 "$query_pid" 2>/dev/null; do
    # Copy a bounded log sample; interrupt only after the target object is identified.
    if "${k[@]}" --request-timeout=6s exec "$pod" -- sh -c \
        'tail -q -c 4194304 /opt/flink/log/*.log' > "$out/$phase/worker.log" 2>/dev/null &&
        python3 "$base/verify-offline.py" "$out/$phase/worker.log" "$out/storage.txt" \
          > "$out/$phase/download-error.txt" 2>/dev/null; then
      # Stop the retrying query in this one-purpose reader after the evidence appears.
      "${k[@]}" exec "$pod" -- pkill -TERM -x java || true
      break
    fi
    sleep 2
  done
fi
wait "$query_pid" || sql_rc=$?
log="$out/$phase/sql.log"
if [[ $phase == offline ]]; then
  # The embedded Flink workers write detailed download diagnostics here.
  # shellcheck disable=SC2016 # The reader Pod expands the paths below.
  "${k[@]}" exec "$pod" -- sh -c 'for f in /opt/flink/log/*.log; do [ ! -f "$f" ] || tail -c 4194304 "$f"; done' > "$out/$phase/worker.log"
  python3 "$base/verify-offline.py" "$out/$phase/worker.log" "$out/storage.txt" | tee "$out/$phase/download-error.txt"
  if grep -Eq '^\| *[0-9]+ *\|' "$log"; then echo '예상하지 않은 읽기 성공' >&2; exit 1; fi
  echo 'remote_access_failure_observed'
else
  if [[ $sql_rc != 0 ]] || grep -Eq '\[ERROR\]|Exception in thread' "$log"; then
    tail -30 "$log" >&2; exit 1
  fi
  if [[ $phase == write ]]; then
    completed=$(grep -c 'Complete execution of the SQL update statement' "$log" || true)
    if [[ $completed != 4 ]]; then echo "Expected four completed writes, got $completed" >&2; exit 1; fi
    echo "completed_writes=$completed"
  elif [[ $phase == recovered ]]; then
    python3 "$base/verify-read.py" "$log" "$out/healthy/rows.json"
    echo 'healthy_and_recovered_rows=identical'
  else
    python3 "$base/verify-read.py" "$log"
  fi
fi
"${k[@]}" delete pod "$pod" --grace-period=1 --timeout=60s >/dev/null

#!/usr/bin/env bash
set -euo pipefail
action=${1:?사용법: probe.sh start/stop/verify RUN_DIRECTORY}
out=${2:?실행 기록 디렉터리}
base=$(cd "$(dirname "$0")" && pwd)
ctx=$(cat "$out/kube-context")
uid=$(cat "$out/namespace-uid")
k=(kubectl --context "$ctx" -n fluss-scale)
[[ $uid =~ ^[0-9a-f-]{36}$ &&
   $uid == "$("${k[@]}" get namespace fluss-scale -o jsonpath='{.metadata.uid}')" ]]
remote="/tmp/fluss-scale-probe-$uid"
in_pod() { "${k[@]}" exec flink-client -- "$@"; }

case "$action" in
  start)
    [[ ! -e "$out/probe.tsv" ]] || { echo '기존 측정 파일이 있습니다.' >&2; exit 1; }
    build=$(mktemp -d "$out/probe-build.XXXXXXXX")
    in_pod cat /opt/flink/lib/fluss-flink-2.3-1.0.0.jar > "$build/connector.jar"
    javac --release 17 -cp "$build/connector.jar" -d "$build" "$base/ScaleProbe.java"
    rm "$build/connector.jar"
    in_pod mkdir "$remote"
    "${k[@]}" exec -i flink-client -- sh -c 'cat > "$1/ScaleProbe.class"' sh "$remote" \
      < "$build/ScaleProbe.class"
    in_pod sh -c '
      cd "$1"
      (timeout --kill-after=10s 1200s java -Xmx192m --add-opens=java.base/java.nio=ALL-UNNAMED \
        -cp ".:/opt/flink/lib/*" \
        ScaleProbe "$1/stop" > client.log 2>&1
       echo "$?" > exit-code) </dev/null >/dev/null 2>&1 &
    ' sh "$remote"
    # Wait for both a confirmed append and a probe row delivered by the scanner.
    if ! in_pod sh -c '
      cd "$1"
      for i in $(seq 1 60); do
        if [ -f exit-code ]; then cat client.log >&2; exit 1; fi
        if [ -s events.tsv ] && awk -F "\t" '\''$1=="write" && $2=="ok" {w=1}
          $1=="row" && $6>=810000 {r=1} END {exit !(w && r)}'\'' events.tsv; then exit 0; fi
        sleep 1
      done
      exit 1
    ' sh "$remote"; then
      in_pod touch "$remote/stop"
      echo '예열 실패. stop 명령으로 측정 파일을 보존하세요.' >&2
      exit 1
    fi
    echo 'probe ready'
    ;;
  stop)
    in_pod test -d "$remote" || { echo '회수할 연속 관측 작업이 없습니다.' >&2; exit 1; }
    in_pod touch "$remote/stop"
    complete=0
    if in_pod sh -c '
      for i in $(seq 1 30); do
        [ -f "$1/exit-code" ] && exit 0
        sleep 1
      done
      exit 1
    ' sh "$remote"; then complete=1; fi
    in_pod cat "$remote/client.log" > "$out/probe-client.log"
    if [[ $complete == 1 ]]; then
      in_pod cat "$remote/exit-code" > "$out/probe-exit-code"
    else
      echo incomplete > "$out/probe-exit-code"
    fi
    if in_pod test -f "$remote/events.tsv"; then
      in_pod cat "$remote/events.tsv" > "$out/probe.tsv"
    fi
    [[ $(cat "$out/probe-exit-code") == 0 && -s $out/probe.tsv ]] ||
      { echo '관찰 도구 종료 상태를 확인하세요. 수집한 파일을 보존합니다.' >&2; exit 1; }
    ;;
  verify)
    [[ -s "$out/probe.tsv" && -f "$out/probe-exit-code" &&
       $(cat "$out/probe-exit-code") == 0 ]] ||
      { echo "정상 종료된 연속 관측 기록이 필요합니다." >&2; exit 1; }
    {
      cat "$base/../steady-state/sql/connect.sql"
      echo 'SELECT event_id, note FROM ops.scale_events WHERE event_id >= 810000 ORDER BY event_id;'
    } | "${k[@]}" exec -i flink-client -- timeout --kill-after=5s 150s \
      /opt/flink/bin/sql-client.sh -f /dev/stdin > "$out/probe-final.txt" 2>&1
    python3 "$base/probe_verify.py" "$out"
    ;;
  *) exit 2 ;;
esac

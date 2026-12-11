#!/usr/bin/env bash
# Snapshot the lab's data mount, or replace the observed Pod and compare it.
set -euo pipefail
mode=${1:?before 또는 replace}
out=${2:?실행 기록 디렉터리}
base=$(cd "$(dirname "$0")" && pwd)
ctx=$(cat "$out/kube-context")
ns=fluss-pvc
pod=tablet-server-0
k=(kubectl --context "$ctx" -n "$ns")
uid=$(cat "$out/namespace-uid")
[[ -n $uid && $uid == "$("${k[@]}" get namespace "$ns" -o jsonpath='{.metadata.uid}')" ]] || {
  echo "실습 네임스페이스의 UID가 다릅니다." >&2; exit 1;
}
files() {
  "${k[@]}" exec "$pod" -- sh -ec \
    'cd /tmp/fluss/data && find . -type f -path "./ops/probe_events-*/log-*/*.log" -print' | sort
}
case $mode in
  before)
    [[ ! -e $out/replacement-uid ]] || { echo "이미 교체를 시작한 실행입니다." >&2; exit 1; }
    bash "$base/observe-storage.sh" "$ctx" | tee "$out/before.txt"
    files | tee "$out/before-files.txt"
    test -s "$out/before-files.txt" || { echo "교체 전 로그 파일이 없습니다." >&2; exit 1; }
    ;;
  replace)
    [[ -s $out/before-files.txt ]] || { echo "교체 전 파일 표본이 필요합니다." >&2; exit 1; }
    old=$(sed -n 's/^pod_uid=//p' "$out/before.txt")
    [[ $old =~ ^[0-9a-fA-F-]{36}$ ]] || { echo "교체 전 Pod UID가 필요합니다." >&2; exit 1; }
    if [[ ! -f $out/replacement-uid ]]; then
      [[ $old == "$("${k[@]}" get pod "$pod" -o jsonpath='{.metadata.uid}')" ]] || {
        echo "Pod가 기준 표본 이후 바뀌었습니다." >&2; exit 1;
      }
      "${k[@]}" logs "$pod" > "$out/before-tablet.log"
      (set -C; printf '%s\n' "$old" > "$out/replacement-uid")
    fi
    [[ $(cat "$out/replacement-uid") == "$old" ]]
    current=$("${k[@]}" get pod "$pod" --ignore-not-found -o jsonpath='{.metadata.uid}')
    if [[ $current == "$old" ]]; then
      printf '{"kind":"DeleteOptions","apiVersion":"v1","preconditions":{"uid":"%s"}}' "$old" |
        "${k[@]}" delete --raw "/api/v1/namespaces/$ns/pods/$pod" -f - > /dev/null
    fi
    deadline=$((SECONDS + 120))
    while :; do
      current=$("${k[@]}" get pod "$pod" --ignore-not-found --request-timeout=5s -o jsonpath='{.metadata.uid}')
      [[ -n $current && $current != "$old" ]] && break
      (( SECONDS < deadline )) || { echo "120초 안에 새 Pod UID를 확인하지 못했습니다." >&2; exit 1; }
      sleep 1
    done
    "${k[@]}" wait --for=condition=Ready "pod/$pod" --timeout=180s
    bash "$base/observe-storage.sh" "$ctx" | tee "$out/after.txt"
    python3 "$base/check-replacement.py" "$out"
    files | tee "$out/after-files.txt"
    diff -u "$out/before-files.txt" "$out/after-files.txt"
    ;;
  *) echo "before 또는 replace를 지정하세요." >&2; exit 2 ;;
esac

#!/usr/bin/env bash
set -euo pipefail
run_dir=$(cd "${1:?환경 준비 실행 기록 디렉터리}" && pwd)
lab=${run_dir##*/}
[[ $lab =~ ^fluss-ch01-[0-9]{14}-[0-9]+$ ]]
base=$(cd "$(dirname "$0")/../kind" && pwd)
bash "$base/owned-nodes.sh" delete "$run_dir" "$lab"

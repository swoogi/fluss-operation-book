#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 || ! -d $1 ]]; then
  echo "사용법: $0 <환경 준비 실행 기록 디렉터리>" >&2
  exit 2
fi
run_dir=$(cd "$1" && pwd)
lab=${run_dir##*/}
if [[ ! $lab =~ ^fluss-ch01-[0-9]{14}-[0-9]+$ ]]; then
  echo "환경 준비 전용 클러스터 이름을 확인하세요: $lab" >&2
  exit 2
fi
context=$(docker context show)
if [[ ! -f $run_dir/docker-context || $(cat "$run_dir/docker-context") != "$context" ]]; then
  echo "실습을 시작한 Docker 컨텍스트에서 정리하세요." >&2
  exit 1
fi
KIND_EXPERIMENTAL_PROVIDER=docker kind delete cluster \
  --name "$lab" --kubeconfig "$run_dir/kubeconfig"

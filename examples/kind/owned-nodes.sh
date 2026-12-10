#!/usr/bin/env bash
# Identify even retained, partly initialized kind nodes while their API is unavailable.
set -euo pipefail
action=${1:?create, check 또는 delete}
out=${2:?실행 기록 디렉터리}
lab=${3:?전용 kind 이름}
[[ -d $out && ( $lab =~ ^fluss-ch01-[0-9]{14}-[0-9]+$ || $lab =~ ^fluss-capacity-[a-z0-9-]+$ ) ]]
export KIND_EXPERIMENTAL_PROVIDER=docker
record=$out/kind-identity
engine=$(docker info --format '{{.ID}}')
[[ -n $engine ]]
node_ids() {
  docker ps --all --quiet --no-trunc --filter "label=io.x-k8s.kind.cluster=$lab" | LC_ALL=C sort
}

if [[ $action == create ]]; then
  shift 3
  # The directory is also a lock against a repeat create using the same record.
  mkdir "$record"
  before=$(node_ids)
  [[ -z $before ]] || { echo "이미 같은 이름의 노드가 있습니다: $lab" >&2; exit 1; }
  printf '%s\n' "$engine" > "$record/engine"
  printf '%s\n' "$lab" > "$record/name"
  rc=0
  kind create cluster --name "$lab" --kubeconfig "$out/kubeconfig" --retain "$@" || rc=$?
  current=$(docker info --format '{{.ID}}')
  [[ $current == "$engine" ]] || { echo "생성 중 Docker 엔진이 바뀌었습니다." >&2; exit 1; }
  node_ids > "$record/nodes.tmp"
  printf '%s\n' "$rc" > "$record/create-status"
  mv "$record/nodes.tmp" "$record/nodes"
  if [[ $rc == 0 && ! -s $record/nodes ]]; then
    echo "성공한 생성에서 노드 ID를 얻지 못했습니다." >&2; exit 1
  fi
  exit "$rc"
fi

[[ $action == check || $action == delete ]]
if [[ ! -f $record/nodes || $(cat "$record/engine") != "$engine" ||
      $(cat "$record/name") != "$lab" ]]; then
  echo "생성 기록과 Docker 엔진·클러스터 이름을 대조할 수 없습니다." >&2; exit 1
fi
current=$(node_ids)
recorded=$(cat "$record/nodes")
if [[ -z $current ]]; then
  echo "이 엔진에 해당 이름의 노드가 없습니다."
  exit 0
fi
if [[ $action == check && $current != "$recorded" ]]; then
  echo "생성 뒤 노드 구성이 바뀌었습니다. 작업을 중단합니다." >&2; exit 1
fi
ids=()
while IFS= read -r id; do
  if [[ ! $id =~ ^[0-9a-f]{64}$ ]] || ! grep -Fqx "$id" "$record/nodes"; then
    echo "생성 당시와 현재의 노드 컨테이너 ID가 다릅니다. 정리를 중단합니다." >&2; exit 1
  fi
  ids+=("$id")
done <<< "$current"
if [[ $action == delete ]]; then
  # kind's Docker provider removes the nodes and their anonymous volumes.
  # Address immutable IDs so a same-name replacement cannot become a target.
  docker rm --force --volumes "${ids[@]}"
fi

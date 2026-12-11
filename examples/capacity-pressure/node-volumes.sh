#!/usr/bin/env bash
set -euo pipefail
out=${1:?실행 기록 디렉터리}
mode=${2:?init/grow/release}
lab=$(cat "$out/kind-name")
[[ $lab =~ ^fluss-capacity-[a-z0-9-]+$ ]]
ctx=kind-$lab
k=(kubectl --kubeconfig "$out/kubeconfig" --context "$ctx")
uid=$("${k[@]}" get namespace kube-system -o jsonpath='{.metadata.uid}')
actual=$(kind get kubeconfig --name "$lab" |
  kubectl --kubeconfig=/dev/stdin get ns kube-system -o jsonpath='{.metadata.uid}')
[[ -n $uid && $uid == "$actual" ]]

workers=("$lab-worker" "$lab-worker2" "$lab-worker3")
sizes=(48 64 80)
require_no_pvs() {
  local pvs
  pvs=$("${k[@]}" get pv -o name) || {
    echo "PV 조회 실패: 파일시스템 작업 중단" >&2
    return 1
  }
  if [[ -n $pvs ]]; then
    printf 'PV가 남아 있습니다:\n%s\n' "$pvs" >&2
    return 1
  fi
}
case "$mode" in
  init)
    [[ ! -e $out/cluster-uid ]]
    "${k[@]}" -n local-path-storage get configmap local-path-config \
      -o jsonpath='{.data.config\.json}' |
      python3 -c 'import json, sys
m=json.load(sys.stdin)["nodePathMap"]
assert m == [{"node":"DEFAULT_PATH_FOR_NON_LISTED_NODES",
              "paths":["/var/local-path-provisioner"]}], m'
    require_no_pvs
    printf '%s\n' "$uid" > "$out/cluster-uid" ;;
  grow|release)
    [[ $uid == "$(cat "$out/cluster-uid")" ]]
    if [[ $mode == grow ]]; then
      target=${3:?늘릴 워커 이름}
      python3 "$(dirname "$0")/volume-choices.py" "$out/batch-2.json" --check "$target"
      [[ $target == "${workers[0]}" || $target == "${workers[1]}" || $target == "${workers[2]}" ]]
    else
      require_no_pvs
    fi ;;
  *) exit 2 ;;
esac

for i in "${!workers[@]}"; do
  worker=${workers[$i]}
  if [[ $mode == grow && $target != "$worker" ]]; then continue; fi
  metadata=$(docker inspect --type container \
    --format '{{.Id}} {{index .Config.Labels "io.x-k8s.kind.cluster"}} {{index .Config.Labels "io.x-k8s.kind.role"}}' "$worker")
  read -r cid cluster role <<< "$metadata"
  [[ $cluster == "$lab" && $role == worker && $cid =~ ^[0-9a-f]{64}$ ]]
  if [[ $mode == release && ! -s $out/$worker.cid ]]; then
    continue
  fi
  if [[ $mode == init ]]; then
    printf '%s\n' "$cid" > "$out/$worker.cid"
  else
    [[ $cid == "$(cat "$out/$worker.cid")" ]]
  fi
  docker exec -i "$cid" bash -es -- "$mode" "${sizes[$i]}" "$uid" <<'NODE'
set -euo pipefail
mode=$1
size=$2
uid=$3
dir=/var/lib/fluss-capacity-lab
img=$dir/tablet.img
dest=/var/local-path-provisioner
read_loops() {
  if ! attached=$(losetup -j "$img"); then
    echo "loop 연결 조회 실패: $img" >&2
    exit 1
  fi
}
if [[ $mode == release && ! -e $dest ]]; then
  [[ ! -e $img && ! -L $dest ]] || exit 1
  echo "no owned mount to release"
  exit 0
fi
if [[ $mode == release ]]; then
  mount_status=0
  mountpoint -q "$dest" || mount_status=$?
  case $mount_status in
    0) ;;
    32)
      if [[ -e $img ]]; then
        read_loops
        [[ -z $attached ]] || { echo "마운트되지 않은 파일의 loop 연결이 남음: $img" >&2; exit 1; }
      fi
      echo "no owned mount to release"
      exit 0 ;;
    *) echo "마운트 지점 조회 실패: $dest" >&2; exit 1 ;;
  esac
fi
if [[ $mode == init ]]; then
  [[ ! -e $dir && ! -L $dir && ! -L $dest ]]
  mkdir -p "$dest"
  entries=$(ls -A "$dest")
  [[ -z $entries ]]
  if mountpoint -q "$dest"; then exit 1; fi
  mkdir -m 700 "$dir"
  printf '%s\n' "$uid" > "$dir/owner"
  (set -C; : > "$img")
  [[ -f $img && ! -L $img && ! -s $img ]]
  truncate -s "${size}M" "$img"
  mkfs.ext4 -q -m 0 "$img"
  mount -o loop "$img" "$dest"
fi
[[ -f $img && ! -L $img && $(cat "$dir/owner") == "$uid" ]]
device=$(findmnt -rn -M "$dest" -o SOURCE)
[[ $device =~ ^/dev/loop[0-9]+$ ]]
read_loops
[[ $attached == "$device:"* && $attached != *$'\n'* ]]
[[ $(findmnt -rn -M "$dest" -o FSTYPE) == ext4 ]]
if [[ $mode == grow ]]; then
  # A second invocation after a completed resize does not add capacity again.
  target=$(( (size + 32) * 1024 * 1024 ))
  bytes=$(stat -c %s "$img")
  [[ $bytes == $((size * 1024 * 1024)) || $bytes == "$target" ]]
  truncate -s "$target" "$img"
  losetup -c "$device"
  resize2fs "$device"
fi
df -Pk "$dest"
if [[ $mode == release ]]; then
  umount "$dest"
  for ((i=0; i<20; i++)); do
    read_loops
    [[ -z $attached ]] && break
    sleep 1
  done
  read_loops
  [[ -z $attached ]] || { echo "loop 연결이 남음: $img" >&2; exit 1; }
  echo "released $device"
fi
NODE
  if [[ $mode == init ]]; then
    docker exec "$cid" findmnt -rn -M /var/local-path-provisioner -o SOURCE \
      > "$out/$worker.device"
  fi
done

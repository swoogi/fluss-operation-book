# TabletServer의 빈 볼륨에서 복제본 복구

세 워커에 복제 계수 3인 버킷을 하나 배치한다. 마지막 TabletServer 한 대를 줄여 기존 볼륨을 분리하고, 남은 두 서버로 읽기·쓰기를 확인한 다음 그 실습용 PVC 한 개를 삭제한다. 새 볼륨으로 같은 서버가 돌아왔을 때 데이터 파일과 동기화 상태, 클라이언트가 읽은 행을 확인한다. 손실 주입은 **이 절차에서 새로 만든 전용 kind**로 제한한다. 운영 데이터가 있는 볼륨에는 적용하지 않는다.

## 설치

Docker Buildx를 준비하고 [부록의 Docker 점검](../../docs/kind.md)에서 이미지 저장에 필요한 API 버전과 디스크 여유를 확인한다. 필요한 자원은 컨트롤 플레인 1개, 워커 3개, 1Gi RWO PVC 3개다. 기본 StorageClass의 동적 프로비저닝과 PV 회수 정책 `Delete`를 사용한다. 외부 서비스 포트는 열지 않는다. Bash, Python 3, Docker, kind, Helm 3, kubectl이 필요하다. 저장소 루트의 한 Bash 세션에서 실행한다.

```bash
set -euo pipefail
mkdir -p .local
out=$(mktemp -d "$PWD/.local/volume-recovery.XXXXXXXX")
lab=fluss-volume-$(date +%H%M%S)
base=examples/volume-recovery
export KUBECONFIG="$out/kubeconfig"
ctx=kind-$lab
printf '%s\n' "$lab" > "$out/lab"
printf '%s\n' "$ctx" > "$out/kube-context"
kind create cluster --name "$lab" --config examples/kind/multi-worker.yaml \
  --image kindest/node:v1.36.4 --kubeconfig "$KUBECONFIG" --wait 180s
bash examples/kind/dedicated.sh record "$out" volume
```

노드의 플랫폼을 확인해 Docker Hub에서 Fluss와 ZooKeeper를 받는다. [1장의 Dockerfile](../first-deployment/Dockerfile.flink)로 Flink 기본 이미지에 Maven Central의 Fluss 커넥터를 넣어 SQL Client를 빌드한다. 이 장에서는 세 워커 모두에 서버와 클라이언트 이미지를 적재한다.

```bash
node_image=$(docker inspect "$lab-control-plane" --format '{{.Image}}')
platform=$(docker image inspect "$node_image" --format '{{.Os}}/{{.Architecture}}')
image=fluss-ops/flink-sql:2.3.0-fluss-1.0.0
docker pull --platform "$platform" apache/fluss:1.0.0
docker pull --platform "$platform" zookeeper:3.9.2
first=examples/first-deployment
docker buildx build --platform "$platform" --load -t "$image" \
  -f "$first/Dockerfile.flink" "$first"
docker image save --platform "$platform" -o "$out/servers.tar" \
  apache/fluss:1.0.0 zookeeper:3.9.2
docker image save --platform "$platform" -o "$out/client.tar" "$image"
for file in servers client; do
  kind load image-archive --name "$lab" "$out/$file.tar" \
    --nodes "$lab-worker,$lab-worker2,$lab-worker3"
done
k() { kubectl --context "$ctx" -n fluss-volume "$@"; }
sql() { bash "$base/session.sh" "$out" "$@"; }
observe() { python3 "$base/observe.py" "$out"; }
change() { python3 "$base/change.py" "$out" "$1"; }
files() {
  bash "$base/segments.sh" "$out" --sizes tablet-server-2
}
CLIENT_IMAGE="$image" bash "$base/deploy.sh" "$out"
k get pods,sts,pvc -o wide
```

배포 시 새 네임스페이스 `fluss-volume`의 UID를 기록한다. 세 워커에 [4장의 배치 조건](../worker-placement/values.yaml)과 [2장의 PVC](../tablet-pvc/values-pvc.yaml), [이 장의 최소 ISR 및 초기 파일 조회](values.yaml)를 적용한다. ZooKeeper 대기는 150초, Helm 설치는 5분, SQL 클라이언트 준비는 180초다. 각 SQL 세션은 150초 안에 종료하며, SQL 본문의 오류도 검사한다.

## 기준 표본과 복제 축소

```bash
sql create | tee "$out/create.txt"
sql write 1201 | tee "$out/write-1201.txt"
sql read | tee "$out/read-1201.txt"
observe | tee "$out/before.json"
files | tee "$out/files-before.txt"
change detach | tee "$out/detach.txt"
python3 "$base/wait-state.py" "$out" down | tee "$out/down.json"
sql write 1202 | tee "$out/write-1202.txt"
sql read | tee "$out/read-1202.txt"
bash "$base/segments.sh" "$out" tablet-server-{0,1} | tee "$out/segments-down.txt"
```

세션이 반환한 1201, 1202를 각각 한 번씩 확인한다. `change detach`는 등록 정보와 실제 Pod, 마운트된 PVC를 연결하고 시작 상태와 비교한 뒤 전용 StatefulSet의 복제 수를 3에서 2로 줄인다. 대상이 등록 목록과 Pod 목록에서 빠지고 남은 두 서버가 ISR이며 그중 하나가 리더일 때만 진행한다. `wait-state.py`는 각 관찰 후 2초 기다리며 반복 시작 기한은 180초다. 기한 직전에 시작한 마지막 조회가 끝나면 판정한다. 할당에는 원래 서버 세 개가 남는다. SQL 출력이 기대값과 다르거나 다음 단계의 조건을 충족하지 못하면 더 진행하지 않고 해당 표본과 로그를 확인한다.

## 하나의 PVC를 제거하고 빈 볼륨으로 복구

```bash
change lose | tee "$out/delete.txt"
```

### 이전 PVC와 PV의 회수 확인

```bash
pv=$(python3 - "$out/before.json" <<'PY'
import json, sys
print(json.load(open(sys.argv[1]))["claims"]["data-tablet-server-2"]["pv"])
PY
)
for res in pvc/data-tablet-server-2 "pv/$pv"; do
  found=$(k get "$res" --ignore-not-found -o name)
  if [[ -n $found ]]; then
    k wait --for=delete "$res" --timeout=90s
  fi
  found=$(k get "$res" --ignore-not-found -o name)
  [[ -z $found ]]
  echo "$res removed"
done | tee "$out/reclaim.txt"
```

두 리소스의 삭제가 확인되면 12.3절의 표본 수집과 복구로 이어간다.

```bash
observe | tee "$out/lost.json"
change restore | tee "$out/restore.txt"
python3 "$base/wait-state.py" "$out" after | tee "$out/after.json"
k logs tablet-server-2 -c inspect-volume | tee "$out/new-volume.txt"
files | tee "$out/files-after.txt"
bash "$base/segments.sh" "$out" tablet-server-{0,1,2} | tee "$out/segments-after.txt"
sql write 1203 | tee "$out/write-1203.txt"
sql read | tee "$out/read-1203.txt"
python3 "$base/check.py" "$out"
```

`lose`는 kind 전용 이름과 실제 클러스터 UID, 전용 네임스페이스 UID를 확인한다. 대상 Pod가 없고 복제본 두 개가 동기화된 상태에서 최초 PVC·PV UID, PV의 claimRef와 회수 정책을 확인하고 PVC UID를 삭제 선행 조건으로 전달한다. `restore`는 기존 PVC와 PV가 모두 사라진 것을 확인한 뒤 다시 3대로 늘린다. 삭제 대기 실패 시 PV finalizer와 프로비저너 이벤트를 확인한다. 복구를 기다리는 도구와 마지막 검증기는 새 Ready Pod의 `data` 볼륨이 대상 PVC 이름을 참조하고, Bound PVC가 지정한 PV의 `claimRef.uid`가 해당 PVC의 새 UID와 일치하는지 확인한다. 이전 표본과 비교해 Pod·PVC·PV UID와 PV 이름이 바뀌어야 한다. `Pending`이면 워커 배치와 새 PVC 바인딩을, Pod가 실행됐지만 ISR이 그대로면 서버 등록과 해당 버킷의 복제 로그를 점검한다.

## 운영 후보의 볼륨 조회 (14장)

바인딩을 확인할 TabletServer Pod를 고른다. 12장의 복구 직후라면 다음 명령으로 각 복제본이 사용하는 데이터 PVC·PV, 워커의 존과 PV의 노드 제약을 읽는다.

```bash
for pod in tablet-server-{0,1,2}; do
  bash examples/volume-recovery/inspect-replica-volume.sh "$ctx" fluss-volume "$pod"
done
```

운영 후보에서는 컨텍스트와 네임스페이스·Pod 이름을 해당 환경 값으로 바꾼다. 공식 차트 기본값으로 설치해 `data`가 `emptyDir`이면 워커와 `type=emptyDir`가 표시된다. Pod 교체 뒤의 데이터 복구 여부를 남은 복제본과 새 Pod의 ISR 합류로 확인한다. PVC를 활성화했고 클래스가 있으면 해당 StorageClass의 프로비저너와 바인딩 모드가 나온다. 클래스가 없는 정적 PV는 상세 출력의 `Source`와 `Node Affinity`를 기록한다. CSI 볼륨은 `Driver`도 확인한다.

## 정리

새 Bash에서는 처음 만든 클러스터와 같은 `kube-context`를 가진 `.local/volume-recovery.*` 디렉터리의 실제 경로를 `out`에 지정하고, 처음 사용한 Docker 엔진을 선택한다. 다음 명령은 네 Pod의 로그를 한 번씩 조회한다.

```bash
export KUBECONFIG="$out/kubeconfig"
ctx=$(cat "$out/kube-context")
if ! bash examples/first-deployment/collect-logs.sh "$ctx" \
    fluss-volume "$out" coordinator-server-0 tablet-server-{0,1,2}; then
  printf '%s\n' '로그 수집 일부 실패. 표시된 디렉터리의 오류를 확인하세요.' >&2
fi
```

한 Pod라도 수집에 실패하면 종료 코드는 1이다. 출력된 디렉터리에서 성공한 Pod의 `.log`와 실패한 Pod의 `.err`·`.partial`을 확인한다. 서버 2를 분리한 동안에는 `tablet-server-2.err`에 NotFound가 남는다. 복구 후 다시 수집하면 새 Pod의 로그가 별도 디렉터리에 저장된다. 필요한 기록을 확보했거나 누락 사유를 남기고 실습을 끝내기로 결정하면 다음 삭제 블록을 실행한다.

```bash
base=examples/volume-recovery
lab=$(cat "$out/lab")
export KUBECONFIG="$out/kubeconfig"
bash examples/kind/dedicated.sh delete "$out" volume
```

정리 도구는 시작할 때 저장한 Docker 엔진 ID·kube-system UID를 대조하고 전용 네임스페이스 정리가 성공한 뒤 kind를 삭제한다. API 조회 또는 식별자 대조가 실패하면 해당 클러스터와 기록을 남긴다.

호스트의 JSON, SQL 출력과 로그를 보존한다. 같은 실습을 반복할 때는 새 kind와 빈 실행 디렉터리에서 시작한다. [macOS Colima 실행 기록](../../test-results/reader/ch12.md#새-볼륨의-식별자와-데이터)

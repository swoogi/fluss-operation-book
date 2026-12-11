# 워커별 볼륨 여유와 버킷 로그 측정

실습 전용 kind 노드 세 대에서 서로 다른 ext4 파일시스템을 만들고, 동일 버킷의 데이터를 두 번 쓴 후 워커 한 곳의 파일시스템을 확장한다. 각 입력과 확장 사이에 Pod에서 측정한 가용 바이트와 로컬 로그 길이를 보존한다. 두 배치의 쓰기가 끝난 뒤 기존 복제본과 저장한 데이터를 유지한 채 확장하고, 새 SQL 세션에서 다시 조회한다.

## 전용 클러스터와 이미지

macOS·Colima의 Docker Linux 엔진 4 CPU·8GiB에서 실행했다. Bash, Python 3, Docker, kubectl, Helm 3, kind, Docker Buildx를 준비한다. 호스트에서 Docker Linux 엔진의 privileged kind 노드를 실행할 권한이 필요하다. 노드 이미지에 mkfs.ext4, resize2fs, losetup이 있어야 하고 VM 커널이 loop와 ext4를 지원해야 한다. [부록의 Docker 점검](../../docs/kind.md)에서 이미지 저장에 필요한 API 버전과 아카이브·노드 이미지를 담을 파일시스템 여유를 확인한다. 별도 공개 포트는 사용하지 않는다.

아래는 저장소 루트에서 새 Bash 세션으로 실행한다. 세 worker의 root 디스크와 별도로 **새 일반 파일 세 개**를 만든다. 이 파일의 최초 논리 크기는 48·64·80MiB이며, 가장 여유가 적은 복제본 워커 하나에 32MiB를 더하는 것이 상한이다. Thin 파일의 실제 VM 디스크 소비는 입력과 파일시스템 메타데이터 등에 따라 달라진다. 이 실습은 기존 파일시스템이나 실제 블록 디스크를 포맷할 경로를 인자로 받지 않는다.

```bash
set -euo pipefail
base=examples/capacity-pressure
mkdir -p .local
out=$(mktemp -d "$PWD/.local/capacity-pressure.XXXXXXXX")
lab=fluss-capacity-$(date +%H%M%S)
printf '%s\n' "$lab" > "$out/kind-name"
export KUBECONFIG="$out/kubeconfig"
ctx=kind-$lab
bash examples/kind/owned-nodes.sh create "$out" "$lab" \
  --config examples/kind/multi-worker.yaml --image kindest/node:v1.36.4 \
  --wait 180s
kubectl --context "$ctx" get nodes
```

노드의 플랫폼에 맞춰 Docker Hub에서 Fluss와 ZooKeeper를 받는다. [1장의 Dockerfile](../first-deployment/Dockerfile.flink)로 Flink 기본 이미지에 Maven Central의 Fluss 커넥터를 추가해 SQL Client를 빌드한다. 세 워커 어디서든 Pod를 시작할 수 있게 두 아카이브를 각 워커에 적재한다.

```bash
node_image=$(docker inspect "$lab-control-plane" --format '{{.Image}}')
platform=$(docker image inspect "$node_image" --format '{{.Os}}/{{.Architecture}}')
nodes="$lab-worker,$lab-worker2,$lab-worker3"
image=fluss-ops/flink-sql:2.3.0-fluss-1.0.0
docker pull --platform "$platform" apache/fluss:1.0.0
docker pull --platform "$platform" zookeeper:3.9.2
first=examples/first-deployment
docker buildx build --platform "$platform" --load -t "$image" \
  -f "$first/Dockerfile.flink" "$first"
docker image save --platform "$platform" apache/fluss:1.0.0 zookeeper:3.9.2 \
  -o "$out/servers.tar"
docker image save --platform "$platform" "$image" -o "$out/client.tar"
kind load image-archive --name "$lab" --nodes "$nodes" "$out/servers.tar"
kind load image-archive --name "$lab" --nodes "$nodes" "$out/client.tar"
```

여기까지가 환경 준비다. 본문과 함께 진행하는 독자는 **13.1절의 파일시스템 초기화**로 돌아간다.

## 파일시스템 초기화와 서버 배포

초기화 도구는 Docker kind 이름과 kubectl의 kube-system UID를 대조한다. PV가 없는 전용 클러스터에서 실제 프로비저너 설정이 `/var/local-path-provisioner`를 사용하는지 확인한다. 각 노드의 고정 디렉터리는 비어 있어야 한다. 새 파일에 ext4를 만들고 그 지점에 마운트한다. 각 Docker 노드 컨테이너 ID와 클러스터 UID, 파일시스템과 backing 파일을 대조한 뒤에만 조치·해제를 허용한다. `observe.py`도 Pod의 `df`가 반환한 장치를 해당 워커 초기화 때 저장한 장치와 대조한다. 일부 워커만 초기화됐거나 배포 전에 멈췄으면 동일한 실행 디렉터리로 cleanup.sh를 실행한다. 처음 생성할 때부터 Docker 엔진과 노드 컨테이너 ID를 기록하므로, 볼륨 초기화 전에 멈춘 경우에도 같은 정리 명령을 사용한다. PV 조회가 권한 문제로 실패하거나 목록에 PV가 남아 있으면 초기화와 해제를 중단한다.

```bash
bash "$base/node-volumes.sh" "$out" init
CLIENT_IMAGE="$image" bash "$base/deploy.sh" "$out"
k() { kubectl --context "$ctx" -n fluss-capacity "$@"; }
k get pods,pvc,sts -o wide | tee "$out/objects-before.txt"
```

ZooKeeper 준비 상한은 150초, Helm은 5분, 클라이언트 Pod는 150초다. Pending이면 Pod·PVC 이벤트 및 세 워커의 스케줄 가능 여부를 먼저 확인한다.

## 같은 양의 입력 두 차례

```bash
sql() { bash "$base/sql.sh" "$out" "$@"; }
observe() { python3 "$base/observe.py" "$out"; }
sql create | tee "$out/create.txt"
observe > "$out/baseline.json"
sql batch-1 | tee "$out/write-batch-1.txt"
observe > "$out/batch-1.json"
sql batch-2 | tee "$out/write-batch-2.txt"
observe > "$out/batch-2.json"
sql read | tee "$out/read-before.txt"
```

각 SQL 세션은 최대 150초간 기다린 후 종료 신호를 받는다. 한 배치는 16,384개 ID와 행당 512자 SHA-512 16진 문자열을 생성한다. 동기 INSERT의 완료 응답을 확인한 후 **같은 배치를 다시 실행하지 않는다.** 타임아웃이면 먼저 같은 테이블을 읽어 현재 수와 ID를 확인한다. 각 observe는 터미널에 워커·복제본 여부·해당 버킷의 .log 파일 길이 합·가용 바이트·장치를 출력하고 JSON에 상세 상태를 남긴다. 명령당 kubectl 상한은 15초다. 세 워커를 차례대로 조회하므로 입력을 멈춘 상태에서 비교한다.

## 한 워커의 배후 파일시스템 확장

마지막 출력에서 복제본이 있는 워커 두 대 중 여유가 더 적은 워커의 이름을 확인한다. 표에서 워커 이름 전체를 읽어 직접 선택한다. 이 실습에서는 해당 워커의 local-path 디렉터리 전체에 한 파일시스템이 연결되어 있다. `grow`는 backing 일반 파일을 32MiB 늘리고 loop 장치와 ext4의 크기를 갱신한다. 두 번째 호출은 같은 목표 크기를 사용한다. 운영 환경의 CSI 볼륨, 스토리지 풀, 노드 파일시스템은 각각 증설 절차와 권한을 확인한다.

```bash
python3 "$base/volume-choices.py" "$out/batch-2.json"
```

표에서 리더와 팔로워의 `available_bytes`를 비교한다. 아래 `hot`에 두 값 중 작은 쪽의 워커 이름 전체를 넣는다. 선택한 워커가 이 조건을 충족해야 확장을 시작한다.

```bash
hot='표에서 선택한 워커 이름'
bash "$base/node-volumes.sh" "$out" grow "$hot" | tee "$out/grow.txt"
observe > "$out/grown.json"
sql read | tee "$out/read-after.txt"
python3 "$base/check.py" "$out"
```

검증기는 할당된 두 서버의 .log가 두 번 증가했는지, 나머지 워커에 해당 버킷 로그가 없는지, 조치한 서버의 실제 파일시스템 크기와 여유 바이트가 모두 늘었는지 판정한다. 같은 SQL을 새 세션에서 두 번 실행해 ID 1~32,768의 유일성과 각 payload도 대조한다. 두 SQL 결과에서 다섯 열로 구성된 집계 행 하나와 완료 행수까지 일치해야 통과한다. [실제 수치·실행 기록](../../test-results/reader/ch13.md#입력과-확장-전후의-공간)

## 정리

새 Bash에서는 처음 사용한 Docker 엔진을 선택한다. 최초 실습 이름과 같은 `kind-name`을 가진 `.local/capacity-pressure.*` 디렉터리의 실제 경로를 `out`에 지정하고, 그 경로의 `kubeconfig`를 `KUBECONFIG`에 지정한다. `base=examples/capacity-pressure`, `ctx=kind-$(cat "$out/kind-name")`을 설정하고 앞서 정의한 `k` 함수를 다시 입력한다.

```bash
if ! k get pods,pvc,sts -o wide > "$out/objects-after.txt"; then
  printf '%s\n' '리소스 목록 저장 실패. 컨텍스트와 API 상태를 확인하세요.' >&2
fi
if ! bash examples/first-deployment/collect-logs.sh "$ctx" \
    fluss-capacity "$out" coordinator-server-0 tablet-server-{0,1,2}; then
  printf '%s\n' '로그 수집 일부 실패. 표시된 디렉터리의 오류를 확인하세요.' >&2
fi
```

실패한 요청의 `.err` 파일을 확인하고 필요한 로그를 다시 수집한다. 필요한 기록을 확보했거나 누락 사유를 기록하고 마치기로 결정한 뒤 정리 도구를 실행한다.

```bash
bash "$base/cleanup.sh" "$out"
```

기록한 UID에 해당하는 실습 네임스페이스를 삭제하고 PV 회수를 기다린다. 각 ext4 마운트의 실제 loop 장치와 backing 파일을 대조해 마운트를 해제한다. 각 파일에 대해 `losetup -j` 조회가 성공하고 연결이 0개이면 전용 kind를 삭제한다. 남은 연결이나 조회 오류로 중단됐다면 해당 워커의 마운트와 backing 파일을 확인하고 같은 실행 디렉터리에서 정리를 다시 실행한다. 이미 마운트가 해제된 워커도 남은 연결을 검사한다. 호스트의 측정 결과는 `$out`에 남는다.

# TabletServer를 한 대씩 교체하기

Fluss 버전과 Helm 리비전을 고정하고 세 TabletServer의 Pod를 하나씩 교체한다. 각 교체의 승인 조건은 클러스터 건강 상태, 버킷별 리더·ISR, Pod와 PVC 연결, 이미 쓴 행과 새로 쓴 행을 읽은 결과다. 9장 원고 · [원고 순서로 실행한 kind 기록](../../test-results/rolling-maintenance/2026-12-09-kind-reader.md)

## 전용 환경 배포

저장소 루트의 Bash에서 실행한다. 서로 다른 hostname을 가진 스케줄 가능 워커 3대, 기본 StorageClass(동적 프로비저닝, 1Gi RWO 볼륨 3개), 네임스페이스 생성·Helm 배포·Pod exec·eviction 권한, Helm 3, kubectl, Python 3, Bash가 필요하다. 별도 외부 포트나 객체 저장소는 쓰지 않는다. kind에서는 [부록의 세 워커 전환 절차](../../docs/kind.md#세-워커-클러스터로-전환하기)를 따라 제어면 하나와 서로 다른 hostname의 워커 세 대가 모두 Ready인지 확인한다. 이 절차는 4 CPU·8GiB Colima VM에 제어면과 워커 세 대를 함께 띄워 실행했다.

```bash
set -euo pipefail
ctx=$(kubectl config current-context)
kubectl --context "$ctx" get nodes -L kubernetes.io/hostname
kubectl --context "$ctx" get storageclass
base=examples/rolling-maintenance
mkdir -p .local
out=$(mktemp -d "$PWD/.local/rolling-maintenance.XXXXXXXX")
printf '%s\n' "$ctx" > "$out/kube-context"
```

새 kind에는 호스트의 SQL 이미지가 없다. 부록에서 만든 `kind-클러스터이름` 컨텍스트를 선택한 상태에서 노드 플랫폼에 맞게 클라이언트를 빌드하고 서버 이미지와 함께 모든 노드에 적재한다. Docker 클라이언트와 엔진은 `docker image save --platform`을 지원하는 API 1.48 이상이어야 한다.

```bash
lab=${ctx#kind-}
arch=$(kubectl --context "$ctx" get nodes \
  -o jsonpath='{.items[0].status.nodeInfo.architecture}')
platform="linux/$arch"
export CLIENT_IMAGE=fluss-ops/flink-sql:2.3.0-fluss-1.0.0
first=examples/first-deployment
docker build --platform "$platform" -t "$CLIENT_IMAGE" \
  -f "$first/Dockerfile.flink" "$first"
docker pull --platform "$platform" apache/fluss:1.0.0
docker pull --platform "$platform" zookeeper:3.9.2
docker image save --platform "$platform" -o "$out/images.tar" \
  "$CLIENT_IMAGE" apache/fluss:1.0.0 zookeeper:3.9.2 &&
  kind load image-archive "$out/images.tar" --name "$lab" &&
  rm "$out/images.tar"
```

이 장의 배포 스크립트는 클러스터 DNS 도메인이 `cluster.local`인 환경을 전제로 한다. 다른 도메인을 쓰려면 1장처럼 ZooKeeper 주소와 두 Fluss 서버의 광고 주소를 해당 도메인에 맞춰야 한다.

일반 Kubernetes에서는 위 블록 대신 노드가 가져올 수 있는 SQL 이미지의 전체 주소를 `CLIENT_IMAGE`로 내보낸다. 1장에서 게시한 주소가 `client_image`에 있다면 `export CLIENT_IMAGE="$client_image"`를 실행한다. 두 환경 모두 이미지 준비가 끝난 뒤 아래 배포 명령을 실행한다.

```bash
k() { kubectl --context "$ctx" -n fluss-roll "$@"; }
sql() { bash "$base/session.sh" "$out" "$@"; }
observe() { python3 "$base/observe.py" "$ctx"; }
bash "$base/deploy.sh" "$out"
k get pod,sts,pvc,pdb -o wide
```

예제는 빈 네임스페이스 `fluss-roll`을 만들고 UID를 저장한다. 새로 배포한 차트의 TabletServer에는 [4장의 배치 조건](../worker-placement/values.yaml), [2장의 PVC](../tablet-pvc/values-pvc.yaml), [9장의 PDB와 최소 ISR 값](values.yaml)이 적용된다. ZooKeeper 대기는 150초, Helm 설치는 5분, SQL Pod 준비는 180초가 상한이다. Pending이면 Pod 이벤트부터 확인하고 각 PVC가 바인딩될 수 있는 워커가 있는지 조사한다.

## 초기 테이블과 상태

```bash
sql create
sql write 900 | tee "$out/write-900.txt"
sql read | tee "$out/read-900.txt"
python3 "$base/verify-read.py" "$out/read-900.txt" 900
observe | tee "$out/before.json"
bash "$base/health.sh" "$ctx" | tee "$out/health-before.txt"
```

조회 판정기는 결과 표의 모든 행에서 ID와 note를 읽고, 닫는 선 다음에 표시된 SQL 완료 건수와 실제 행 수를 대조한다. 표가 중간에서 잘렸거나 값·순서·건수가 예상과 다르면 다음 교체 전에 해당 조회 기록을 확인한다.

`create`는 세 버킷에 각각 복제본 세 개를 배치하고 쓰기 확인 방식을 `all`로 설정한다. 상태 변경을 동반하는 create와 각 INSERT는 빈 데이터베이스에서 한 번씩 실행한다. SQL 한 세션의 제한 시간은 150초다. `observe.py`는 검증용 테이블의 세 버킷과 서버 ID 0·1·2를 읽고 Pod UID·노드·PVC UID·PV 이름·PDB 허용량을 JSON으로 기록한다. 세 서버가 등록되고 테이블이 생긴 뒤 실행한다. 버킷 수나 서버 ID가 다른 클러스터에는 이 도구의 고정된 경로를 그대로 적용할 수 없다.

## 한 대의 교체

첫 교체 대상으로 Fluss 서버 ID 2를 지정한다.

```bash
target=2
```

**교체 전 표본과 퇴거 요청**

아래 블록은 선택한 서버 한 대를 교체한다. 교체 전에는 그 서버를 빼도 모든 버킷에 ISR이 둘 이상 남아야 한다. 교체 후에는 새 Pod의 Ready, 클러스터 건강 상태 GREEN과 각 버킷의 ISR 세 개를 확인한다. 이어 새 SQL 세션에서 해당 단계까지 쓴 모든 ID를 한 번씩 읽어야 다음 서버로 넘어갈 수 있다. 읽은 ID가 부족하거나 중복이면 재입력 전에 원래 SQL 결과와 서버 로그를 확인한다.

```bash
id=$((903 - target))
pre="$out/pre-$target.json"
post="$out/after-$target.json"
observe | tee "$pre"
bash "$base/evict.sh" "$out" "$pre" "$target" | tee "$out/evict-$target.txt"
bash "$base/health.sh" "$ctx" | tee "$out/health-$target.txt"
observe | tee "$post"
python3 "$base/check.py" "$post" "$target" --previous "$pre"
sql write "$id" | tee "$out/write-$id.txt"
sql read | tee "$out/read-$id.txt"
python3 "$base/verify-read.py" "$out/read-$id.txt" "$id"
```

`evict.sh`는 사전 표본으로 다른 ISR 두 개와 PDB 허용량을 검사하고, CoordinatorServer Pod에서 교체 대상이 아닌 TabletServer의 리스너를 호출해 첫 GREEN을 확인한다. 같은 경로로 연속 관찰을 시작하고 같은 명령 안에서 저장한 Pod UID를 precondition으로 붙여 `policy/v1` Eviction을 제출한다. 위 절차는 다른 작업자가 같은 클러스터의 유지보수를 동시에 진행하지 않는 조건이다. Eviction이 거부되면 상태를 재수집한다. 새 UID의 Ready 대기는 최대 180초다. 클러스터 건강 RPC의 서버 응답 대기는 호출당 5초다. 건강 RPC가 반환하는 리더 수와 동기화 복제본 수는 클러스터 합계다. 각 UTC 시각은 RPC를 보내기 직전에 기록한다. 버킷별 ISR 목록은 교체 전후의 JSON에서 따로 대조한다. 기준 GREEN 다음의 표본 12회는 실행 디렉터리의 `during-<서버 ID>.txt`에 남는다. YELLOW를 놓쳤다면 관찰 사이의 상태는 미확인으로 기록한다. 중간 표본에서 `status=1`은 YELLOW다. 연결 오류나 건강 출력이 없는 경우에는 그 시점의 상태가 미확인이다. 교체 후에도 GREEN이나 테이블 ISR 조건이 충족되지 않으면 다음 eviction을 중단하고 세 서버의 상태와 CoordinatorServer 로그를 보존한다.

서버 2의 교체 뒤 조회 검사에서 `PASS 900, 901`이 나오면 다음 대상을 지정한다.

```bash
target=1
```

위의 **교체 전 표본과 퇴거 요청** 블록을 한 번 실행한다. 서버 1이 복귀하고 ID 902까지 검사해 `PASS 900, 901, 902`가 나오면 마지막 대상을 지정한다.

```bash
target=0
```

같은 블록을 한 번 더 실행한다. 서버 0이 복귀하고 ID 903까지 포함한 `PASS 900, 901, 902, 903`을 확인한 뒤 로그를 보존한다.

## 로그와 정리

```bash
k get pod,sts,pvc,pdb -o wide > "$out/objects-after.txt"
```

```bash
bash examples/first-deployment/collect-logs.sh "$ctx" fluss-roll "$out" \
  coordinator-server-0 tablet-server-{0,1,2} &&
  echo '모든 Pod 로그 저장 완료'
```

수집할 때마다 새 디렉터리가 생긴다. 일부 Pod의 로그를 받지 못하면 그 디렉터리의 `.err`를 읽고 수집 명령만 다시 실행한다. 필요한 기록을 확보한 뒤 다음 블록으로 네임스페이스를 삭제한다.

```bash
bash "$base/cleanup.sh" "$out"
```

정리는 시작할 때 기록한 UID의 전용 네임스페이스와 그 안의 PVC를 삭제한다. PV 회수는 StorageClass 정책을 따른다. 직접 만든 kind 클러스터는 부록의 정리 절차로 마무리한다. 호스트의 SQL 결과와 표본 JSON은 남는다.

[퇴거 전후의 건강 표본과 SQL 재실행 기록](../../test-results/rolling-maintenance/2026-12-08-kind-quality.md)

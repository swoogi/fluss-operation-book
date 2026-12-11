# TabletServer 두 대에서 세 대로 증설하기

스케줄 가능한 워커 세 대, 기본 StorageClass와 1Gi PVC 세 개, Helm 3, kubectl, Bash와 Python 3을 준비한다. [부록의 세 워커 전환 절차](../../docs/kind.md#세-워커-클러스터로-전환하기)로 제어면 하나와 서로 다른 hostname의 Ready 워커 세 대를 구성하거나 같은 조건의 전용 Kubernetes 환경을 사용한다. 실습은 새 네임스페이스에 독립 Fluss 클러스터를 설치한다. 리밸런싱은 이 클러스터 전체에 적용된다. 외부 공개 포트는 필요하지 않다.

저장소 루트의 같은 Bash에서 컨텍스트를 확인하고 실행 디렉터리를 만든다.

```bash
set -euo pipefail
ctx=$(kubectl config current-context)
kubectl --context "$ctx" get nodes -L kubernetes.io/hostname
kubectl --context "$ctx" get storageclass
base=examples/scale-rebalance
mkdir -p .local
out=$(mktemp -d "$PWD/.local/scale-rebalance.XXXXXXXX")
printf '%s\n' "$ctx" > "$out/kube-context"
k() { kubectl --context "$ctx" -n fluss-scale "$@"; }
sql() { python3 "$base/session.py" "$out" "$@"; }
observe() { python3 "$base/observe.py" "$ctx"; }
```

로컬 kind에서는 부록에서 만든 컨텍스트(`kind-클러스터이름`)를 사용한다. 같은 Bash에서 노드의 CPU 아키텍처에 맞춰 SQL 클라이언트를 빌드한다. ZooKeeper와 Fluss 이미지도 받아 아카이브 하나로 모든 노드에 적재한다.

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

이 장의 설치·증설 스크립트는 클러스터 DNS 도메인이 `cluster.local`인 환경을 전제로 한다. 다른 도메인을 쓰려면 1장처럼 ZooKeeper 주소와 두 Fluss 서버의 광고 주소를 해당 도메인에 맞춰야 한다.

일반 Kubernetes 클러스터에서는 위 kind 블록을 건너뛰고, 노드에서 가져올 수 있는 1장 SQL 클라이언트 이미지의 전체 주소를 `CLIENT_IMAGE` 환경 변수로 내보낸다. 준비가 끝나면 두 환경 모두 같은 설치 명령을 실행한다.

```bash
bash "$base/deploy.sh" install "$out"
kubectl --context "$ctx" -n fluss-scale get sts,pods,pvc -o wide
```

배포는 4장의 필수 Pod anti-affinity와 2장의 영구 볼륨 구성을 같은 공식 차트에 넘긴다. [새 kind의 이미지 적재·설치 기록](../../test-results/reader/ch08.md#이미지-적재와-초기-배포)에서 노드별 이미지와 배포 결과를 볼 수 있다. 최초 설치에는 `tablet.numberOfReplicas=2`를 지정한다. ZooKeeper 준비 최대 150초, Helm 대기 최대 5분, SQL 클라이언트 Pod 준비 최대 180초다. Pod가 Pending이면 해당 Pod와 PVC의 describe 이벤트를 먼저 확인한다.

## 증설 전 기준을 기록한다

단계 확인용 INSERT는 각각 한 번만 실행한다. SQL 단계는 매번 새 Flink SQL Client에서 실행하며 최대 150초에 종료 신호를 보낸다. `elapsed_s`는 호스트에서 kubectl exec를 시작하기 직전부터 종료까지의 시간이다. `observe.py`는 Pod 조회와 ZooKeeper의 ls/get으로 동일 테이블의 버킷별 리더·ISR과 할당 서버를 읽는다. 단일 조회 제한은 18초다. 생성 직후 ISR이나 등록/할당 반영이 끝나지 않았다면 최대 2분 동안 관찰만 다시 하고, 수렴하지 않으면 로그를 보존한다. 세 시점의 JSON을 각각 다른 이름으로 보존한다.

```bash
sql create
sql write-before | tee "$out/write-before.txt"
sql read | tee "$out/read-before.txt"
observe | tee "$out/placement-before.json"
python3 "$base/check.py" "$out" before
bash "$base/space.sh" "$out" > "$out/space-before.tsv"
```

실습을 실행하는 호스트의 PATH에 JDK 17 이상의 `javac`가 있어야 한다. [시작 도구](probe.sh)는 실행 중인 Pod의 라이브러리를 사용해 [Fluss 클라이언트](ScaleProbe.java)를 컴파일한다. 쓰기 스레드는 ID 810000부터 한 건씩 보내고 완료 기한 5초, 다음 시도까지 100ms를 둔다. 동시에 읽기 스레드는 여섯 버킷 전체를 구독한다. 빈 poll은 조회한 동안 새 행이 없었다는 뜻이다. 시작 명령은 쓰기 성공과 probe 행 수신을 최대 60초 기다린다. 예열에 성공하면 정상 부하를 최소 5초 더 기록한다.

관측 프로세스는 시작 후 최대 20분간 동작한다. 시작 전 증설부터 8.5절의 종료까지 이어갈 명령을 준비한다. 기한이 지났으면 `probe stop`으로 부분 표본과 종료 코드를 보존한다. 연속 관측을 다시 하려면 전용 네임스페이스를 정리하고 새 실행 디렉터리에서 증설 전 상태부터 시작한다.

```bash
probe() { bash "$base/probe.sh" "$@" "$out"; }
window() { python3 "$base/window.py" "$out" "$@"; }
if probe start; then
  sleep 5
else
  probe stop || printf '회수한 파일과 오류 출력을 확인하세요.\n' >&2
  printf '예열 실패. 증설을 시작하지 마세요. 실행 기록: %s\n' "$out" >&2
fi
```

`probe ready`를 확인한 뒤 다음 블록을 실행한다. 예열에 실패하면 `probe-client.log`와 회수된 관측 파일을 확인한다.

## TabletServer를 한 대 추가한다

워커 세 대 중 두 곳에만 TabletServer가 있어야 한다. 빈 워커에 새 PVC를 바인딩할 수 있는지 확인하고 서버 수를 2에서 3으로 높인다.

```bash
window mark expand-start
bash "$base/deploy.sh" expand "$out"
window mark registered
k get sts,pods,pvc -o wide
observe | tee "$out/placement-registered.json"
python3 "$base/check.py" "$out" registered
bash "$base/space.sh" "$out" > "$out/space-registered.tsv"
sql write-registered | tee "$out/write-registered.txt"
sql read | tee "$out/read-registered.txt"
```

첫 JSON에서 서버 두 대가 각각 여섯 버킷의 복제본을 맡는지 본다. 두 번째 JSON에 새 서버가 등록됐고 기존 할당이 유지되면 진행한다.

## 복제본을 재배치한다

아래 호출은 복제본 분산을 우선하고 이어서 리더 분산을 요청한다. Fluss는 비동기로 작업을 수행하며 호출이 작업 ID를 반환한다. 같은 Bash에서 아래 블록을 붙여 넣으면 요청 결과를 저장하고 그 ID로 완료를 확인한다.

```bash
window mark rebalance-request &&
  sql rebalance | tee "$out/rebalance.txt" &&
  sql wait-status | tee "$out/status.txt" &&
  window mark completed
```

`wait-status`는 이번 요청의 `rebalance.txt`에서 작업 ID를 정확히 한 행 읽는다. 요청 결과와 상태 결과 모두 열 이름, 표의 끝, 완료 건수가 갖춰진 한 행이어야 한다. 같은 ID의 상태가 두 행이면 실패한다. 이어 같은 ID를 `list_rebalance`로 조회해 상태가 `NOT_STARTED`·`REBALANCING`이면 다시 읽는다. 5분 안에 같은 ID의 `COMPLETED`를 확인하고 종료 코드 0을 반환한 경우에만 다음 블록을 실행한다. ID 불일치나 빈 응답이면 원래 ID를 확인한다. 작업이 하나도 없는 배포에서는 `Empty set`이 돌아왔다. 이미 작업이 있는 배포에 다른 ID를 직접 조회하자 현재 ID를 포함한 서버 오류가 돌아왔다. `FAILED`·`CANCELED`, 조회 오류나 기한 초과이면 현재 배치와 CoordinatorServer 로그를 보존하고 멈춘다. 맨 처음 설정한 `pipefail`과 이 블록의 `&&` 때문에 조회가 실패하면 완료 시각도 기록하지 않는다. 상태를 한 번만 읽을 때는 `sql status 작업ID`에 실제 ID를 지정한다. [새 kind에서 블록을 붙여 넣은 결과와 실패 판정](../../test-results/reader/ch08.md#작업-id와-완료-상태)

```bash
observe | tee "$out/placement-after.json"
python3 "$base/check.py" "$out"
bash "$base/space.sh" "$out" > "$out/space-after.tsv"
sql write-after | tee "$out/write-after.txt"
sql read | tee "$out/read-after.txt"
observe | tee "$out/placement-recheck.json"
```

`check.py`는 동일 테이블과 버킷 0~5를 대조한다. 각 시점에 복제본이 버킷당 2개이며 리더가 ISR에 들고 할당과 ISR이 일치해야 한다. 증설 직후에는 이전 리더와 할당이 유지되고 재배치 완료 후에는 새 서버가 실제 복제본을 맡아야 한다. 서버별 복제본·리더 수는 화면에 출력한다. 단계별 SQL 조회는 ID 801~803 범위만 읽는다. 증설 전에는 801, 서버 등록 후에는 801·802, 재배치 후에는 801·802·803이 각각 한 번씩 나와야 한다.

## 증설 중의 지속 요청을 확인한다

```bash
probe stop && probe verify &&
  k logs coordinator-server-0 > "$out/coordinator-server-0.log" &&
  window report
```

단계 검사가 실패해 실습을 중단할 때도 `stop`으로 먼저 기록을 회수한다. 이 명령은 쓰기를 멈추고 읽기를 3초 더 유지하며 프로세스 종료를 최대 30초 기다린다. Java가 전용 파일에 쓴 쓰기 시도·응답, poll, 행의 ID·버킷·offset·값은 호스트의 `probe.tsv`에 남는다. JVM과 Fluss SDK의 표준 출력·오류는 `probe-client.log`에 모인다. SDK의 버킷 조회 오류와 애플리케이션의 poll·쓰기 실패는 각 파일에서 따로 확인한다. 장부의 열이 깨졌다면 두 원본과 종료 코드를 보존하고 새 실행으로 확인한다. `verify`는 새 SQL 세션에서 최대 150초 동안 probe 행을 읽고 성공 응답을 받은 ID의 값과 출현 횟수, 지속 조회 결과를 대조한다. `report`는 단계별 요청과 실제 서버 작업 시각을 확인하는 데 쓴다. 쓰기 요청의 확인 응답까지 걸린 시간과 같은 행이 읽기 클라이언트에 도착하기까지의 시간은 별도로 해석한다. 응답이 늦거나 시간 초과가 난 ID는 재입력에 앞서 원래 요청과 읽은 결과를 대조한다.

서버 이동 구간은 Coordinator 로그의 UTC 시각을 SQL Pod의 요청 시각과 맞춰 구한다. 여러 호스트에서는 로그 시간대와 두 노드의 시계 오차를 먼저 확인한다. 이동 시작·종료와의 차이가 오차 범위 안인 요청은 경계 표본으로 남긴다. 오차를 모르면 클라이언트에서 측정한 지연과 서버에서 측정한 이동 시간을 따로 보고한다.

12월 9일 지연 측정에서는 208번의 쓰기가 모두 성공했고 poll 1,407회에서 오류는 없었다. 지속 조회와 새 SQL 세션에서 208개 ID와 값을 각각 한 번씩 읽었다. 증설 전 마지막 5초의 최대 쓰기 응답은 416ms, 행 수신은 418ms였고 재배치 명령 구간에는 각각 436ms, 878ms였다. 서버 로그의 이동 구간 732ms 안에 시작한 쓰기는 한 건이었다. 이 쓰기의 대상인 버킷 4는 이미 이동을 마쳤고 당시 재배치 중이던 버킷은 2였다. [구간별 요청 수·지연과 배치 기록](../../test-results/reader/ch08.md#복제본-배치와-지연)

## 다음 서버를 추가하기 전

같은 작업 ID의 완료, 새 서버의 복제본 할당, 각 버킷의 ISR 회복, 읽기·쓰기 오류와 지연을 확인한다. 용량 확보가 목적이면 기존 서버의 파일시스템별 가용 바이트가 목표까지 늘었는지도 확인한다. `expand "$out"`의 기본 시작 수는 2다. StatefulSet의 현재 지정 수가 2인지 확인한 뒤 3을 요청하므로 같은 명령을 다시 실행하면 멈춘다. 현재 세 대에서 한 대를 더 추가하려면 네 번째 워커와 새 볼륨을 먼저 확보하고, 별도의 작업으로 `expand "$out" 3`처럼 예상 시작 수를 지정한다. 이 장의 세 워커 실습과 배치 검사기는 2→3만 검증한다. 운영 릴리스에서는 실제 배포에 사용한 차트 버전과 전체 values를 유지한 채 서버 수를 조정한다.

## 로그 보존과 정리

```bash
bash examples/first-deployment/collect-logs.sh "$ctx" fluss-scale "$out" \
  tablet-server-{0,1,2} &&
  echo '모든 Pod 로그 저장 완료'
```

수집할 때마다 새 디렉터리가 생긴다. 일부 Pod의 로그를 받지 못하면 그 디렉터리의 `.err`를 읽고 수집 명령만 다시 실행한다. 필요한 기록을 확보한 뒤 다음 블록으로 네임스페이스를 삭제한다.

```bash
bash "$base/cleanup.sh" "$out"
```

기록한 컨텍스트에서 네임스페이스 UID가 일치할 때만 삭제한다. PVC도 삭제되므로 데이터를 보존해야 하는 환경에서는 실습 전용 클러스터를 분리한다. 직접 만든 kind는 부록의 절차로 제거한다. 호스트의 JSON과 로그는 남는다. [실제 수행 기록](../../test-results/reader/ch08.md) · [작업 ID 검사와 배치 재실행](../../test-results/reader/ch08.md#별도-실행의-리더-배치)

# 버킷 리더가 있는 kind 워커 중단과 복귀

로그 테이블의 버킷 하나를 추적한다. 세 워커에 TabletServer를 하나씩 배치하고 컨트롤 플레인에 CoordinatorServer·ZooKeeper·Flink SQL Client를 둔다. 관찰·요청 기록은 호스트에서 수집한다. SQL 입력은 동기 배치 INSERT이고 각 조회는 새 세션에서 종료되는 배치 SELECT다.

## 전용 클러스터와 이미지

Docker Buildx, Docker 기반 kind, kubectl, Helm 3, Bash, Python 3이 필요하다. [부록의 Docker 점검](../../docs/kind.md)에서 이미지 저장에 필요한 API 버전과 디스크 여유를 확인한다. 기본 StorageClass에 1Gi PVC 세 개를 만들며 외부 포트는 쓰지 않는다. macOS·Colima 4 CPU·8GiB에서 검증한다. 새 Bash 세션의 저장소 루트에서 전용 클러스터를 만든다.

```bash
set -euo pipefail
base=examples/worker-outage
mkdir -p .local
out=$(mktemp -d "$PWD/.local/worker-outage.XXXXXXXX")
lab=fluss-outage-$(date +%H%M%S)
export KUBECONFIG="$out/kubeconfig"
ctx=kind-$lab
printf '%s\n' "$lab" > "$out/kind-name"
printf '%s\n' "$ctx" > "$out/kube-context"
kind create cluster --name "$lab" --config examples/kind/multi-worker.yaml \
  --image kindest/node:v1.36.4 --kubeconfig "$KUBECONFIG" --wait 180s
bash examples/kind/dedicated.sh record "$out" outage
kubectl --context "$ctx" get nodes -o wide
```

노드의 플랫폼을 확인해 Docker Hub에서 Fluss와 ZooKeeper를 받고, [1장의 Dockerfile](../first-deployment/Dockerfile.flink)로 Flink SQL Client를 빌드한다. 첫 빌드에는 Flink 기본 이미지와 Maven Central의 Fluss 커넥터가 필요하다. 서버 이미지는 모든 노드에, SQL Client는 장애 중에도 실행할 컨트롤 플레인에 적재한다.

```bash
node_image=$(docker inspect "$lab-control-plane" --format '{{.Image}}')
platform=$(docker image inspect "$node_image" --format '{{.Os}}/{{.Architecture}}')
image=fluss-ops/flink-sql:2.3.0-fluss-1.0.0
docker pull --platform "$platform" apache/fluss:1.0.0
docker pull --platform "$platform" zookeeper:3.9.2
first=examples/first-deployment
docker buildx build --platform "$platform" --load -t "$image" \
  -f "$first/Dockerfile.flink" "$first"
docker image save --platform "$platform" apache/fluss:1.0.0 zookeeper:3.9.2 \
  -o "$out/servers.tar"
docker image save --platform "$platform" "$image" -o "$out/client.tar"
kind load image-archive --name "$lab" "$out/servers.tar"
kind load image-archive --name "$lab" --nodes "$lab-control-plane" \
  "$out/client.tar"
```

여기까지 실행하면 클러스터와 이미지가 준비됐다. 본문을 함께 읽는 독자는 **10.1절의 배포 명령**으로 돌아간다.

## 서버 배포와 기준 행

README의 순서로 진행할 때는 이 단계에서 한 번 배포하고 기준 행을 쓴다.

```bash
CLIENT_IMAGE="$image" bash "$base/deploy.sh" "$out"
k() { kubectl --context "$ctx" -n fluss-outage "$@"; }
k get pods,sts,pvc -o wide | tee "$out/objects-before.txt"
python3 "$base/prepare.py" "$out"
python3 "$base/observe.py" "$out"
```

`prepare.py`는 빈 DB에 테이블을 생성하고 ID 1001을 쓴 뒤 새 세션에서 읽는다. `create.txt`에서 버킷 수 1, 복제 계수 3, `client.writer.acks=all`과 서버의 최소 ISR 2를 확인한다. `target.json`의 리더 ID·Pod·워커와 별도로 고정한 세 지원 Pod 위치를 비교한다. 할당과 ISR은 서로 다른 세 서버여야 한다. 기존 데이터가 있거나 주소가 바뀌면 새 전용 환경으로 시작한다. 단독 관찰 명령은 노드·버킷을 읽기만 한다.

## 장애 주입과 결과 확인

```bash
if python3 "$base/exercise.py" "$out"; then
  echo "복구 후 SQL 완료"
else
  echo "실행 기록 유지: $out"
  tail -n 3 "$out/requests.jsonl"
fi
```

`exercise.py`는 모든 노드가 같은 호스트에 있는 **이름이 `fluss-outage-`로 시작하는 전용 kind**만 대상으로 한다. kubectl과 kind가 가리키는 kube-system UID, 네임스페이스 UID, 대상 Docker 컨테이너 ID와 worker 역할 레이블, 리더와 ISR, Pod 배치를 다시 확인한다. 정상 상태에서 중단 직전 표본 수집 → 대상 컨테이너 `docker stop --time 0` → SQL 요청 → 같은 컨테이너 ID로 `docker start` → Node Ready와 ISR 3 확인 → SQL 재검증 순으로 진행한다. 노드 중단 중 쓰기·읽기 완료는 다음 요청으로 넘어가는 조건이다. 호스트에서 Ctrl-C나 종료 요청을 받으면 복귀를 시도한다. 호스트나 프로세스가 강제 종료되면 아래 새 터미널 복구 절차를 사용한다.

ID 1002는 첫 중단 구간에서 클라이언트 프로세스에 실습 전용 8초 제한을 준다. 응답이 없을 때 저장됐는지 따로 판정하는 연습이다. ID 1003과 중단 중 첫 조회는 각각 40초, 실패 시 새 ID 1005 또는 새 조회 세션으로 각각 최대 35초 한 번 더 시도한다. 기준/복구 SQL에는 60초, 컨테이너 종료·시작에는 40·45초, 시작 후 동기화에는 150초의 상한을 둔다. 서비스 회복 후에도 Node Ready 상태의 변화를 볼 수 있게 중단 완료 후 75초까지 False·Unknown 표본을 기다린다. `timeout`에서 3초 이후 강제 종료, 호스트 실행기에서는 명령 전달과 종료 수습에 12초 여유를 둔다. 중단 구간에서 재시도까지 실패하면 오류 로그와 마지막 상태를 남기고 워커를 복구한다.

`requests.jsonl`은 명령 전·후 UTC, 이벤트 ID, 완료 응답 여부를 호스트에 저장한다. `timeline.jsonl`은 Kubernetes Node Ready와 ZooKeeper의 버킷 리더·ISR을 순차 조회한 표본이다. 관찰 하나가 끝난 2초 뒤 다음 표본을 시작한다. 각 읽기 명령의 상한은 20초다. SQL 시간에는 로컬 Flink 실행 환경 기동과 카탈로그 연결이 포함된다. 성공한 각 SELECT는 호스트 장부에서 해당 조회의 시작 지점까지 기록된 쓰기와 대조한다. 먼저 완료 응답을 받은 모든 ID와 내용을 한 번씩 읽어야 한다. 앞서 시도했지만 응답을 받지 못한 ID가 보이면 원래 내용과 같은지 확인한다. 이후에 시도한 ID와 중복 행은 오류다. 성공 응답을 받은 ID 누락, 예상 밖의 ID 또는 중복이 있으면 검증기가 실패한다.

워커 중단 중에 수집한 표본만 보려면 아래 명령을 실행한다. `stop-returned` 이후에 조회를 시작하고 `start-request`까지 조회를 마친 표본의 종료 시각, Ready, 버킷 리더와 ISR이 나온다. 실행 디렉터리의 두 JSONL 파일만 읽으므로 클러스터를 정리한 뒤에도 확인할 수 있다.

```bash
python3 "$base/down_samples.py" "$out"
```

### 새 터미널에서 멈춘 워커 복구

저장소 루트에서 대상 워커가 속한 클러스터 이름을 찾고 그 실행 디렉터리를 선택한다.

```bash
grep -H '^fluss-outage-' .local/worker-outage.*/kind-name
```

아래 첫 줄에 선택한 실제 경로를 넣는다. 원래 셸에서 `DOCKER_HOST`로 엔진을 직접 지정했다면 그 엔드포인트를 다시 지정하고 `DOCKER_CONTEXT`는 해제한다. 이름이 있는 Docker 컨텍스트를 사용했다면 아래처럼 다시 선택한다. 검사기는 현재 엔진 ID와 양쪽 API에서 읽은 kube-system UID를 기록과 대조한다.

```bash
out="$PWD/.local/worker-outage.XXXXXXXX"
export KUBECONFIG="$out/kubeconfig"
export DOCKER_CONTEXT="$(cat "$out/docker-context")"
base=examples/worker-outage
bash examples/kind/dedicated.sh check "$out" outage &&
  python3 "$base/exercise.py" "$out" --restore-only
```

`--restore-only`가 반환하는 값은 저장한 워커 컨테이너 ID다. 워커를 시작한 뒤 아래 명령으로 Ready와 전체 ISR이 함께 돌아오는지 확인한다. 두 조건을 만족하는 표본이 나올 때까지 150초 동안 관찰을 반복한다. 마지막 조회에는 각 명령의 응답 제한 시간이 추가될 수 있다.

```bash
python3 "$base/observe.py" "$out" --wait-restored
```

1004 시도 전에 중단됐다면 요청과 마지막 상태 표본을 보존한다. 멈춰 있는 전용 워커는 `--restore-only`로 시작한 뒤 Node Ready와 ISR을 따로 점검한다. 1004 이후에 중단됐다면 첫 프로세스가 종료된 뒤 원 요청의 SQL 출력과 `requests.jsonl`의 1004 시작 기록을 확인한다. 같은 워커가 Ready이고 세 복제본이 모두 ISR에 돌아왔을 때 아래 명령으로 재개한다. 재개 경로는 전체 ISR을 확인하고 새 SELECT에 보이는 ID를 보존한 뒤, 새로운 점검 ID 1006으로 쓰기와 조회를 확인한다. 1004가 이미 완료됐고 최종 읽기만 실패했다면 재개 경로는 읽기만 수행한다. 기존 읽기 출력이 있으면 새 파일 번호를 붙여 보존하며, 검증기는 마지막 성공한 최종 읽기를 사용한다. 1006이 이미 시도됐다면 다시 보내지 않고 최종 읽기로 결과를 확인한다. 두 복구 쓰기 모두 미확정이면 행이 보여도 완료 응답 검사는 통과하지 않는다.

```bash
python3 "$base/exercise.py" "$out" --finish-restored
```

기본 또는 재개 경로의 마지막 읽기가 끝나면 다음을 실행한다. 판정기는 SQL 표의 열 이름, 모든 행과 완료 건수를 확인한 뒤 각 행을 요청 장부와 대조한다. 첫 데이터 행부터 저장한 발췌에는 열 이름이 없어 판정할 수 없다.

```bash
python3 "$base/check.py" "$out"
cat "$out/requests.jsonl"
cat "$out/timeline.jsonl"
k get pods,sts,pvc -o wide | tee "$out/objects-after.txt"
```

## 로그 보존과 정리

새 Bash에서는 먼저 원래 실행 디렉터리를 `out`에 지정한다. 워커가 아직 멈춰 있으면 앞의 `--restore-only` 절차로 복귀시킨다. 다음 명령은 네 Pod의 로그를 한 번씩 조회한다.

```bash
export KUBECONFIG="$out/kubeconfig"
ctx=$(cat "$out/kube-context")
bash examples/first-deployment/collect-logs.sh "$ctx" fluss-outage "$out" \
  coordinator-server-0 tablet-server-{0,1,2}
```

한 Pod라도 수집에 실패하면 종료 코드는 1이다. 출력된 디렉터리에서 성공한 Pod의 `.log`와 실패한 Pod의 `.err`·`.partial`을 확인한다. 수집 오류를 해소하고 같은 블록을 다시 실행하면 첫 시도 파일과 재시도 파일이 서로 다른 디렉터리에 남는다. 필요한 기록을 확보했거나 누락 사유를 남기고 실습을 끝내기로 결정하면 다음 삭제 블록을 실행한다.

```bash
base=examples/worker-outage
lab=$(cat "$out/kind-name")
export KUBECONFIG="$out/kubeconfig"
bash examples/kind/dedicated.sh delete "$out" outage
```

정리 도구는 시작할 때 저장한 Docker 엔진 ID·kube-system UID를 대조하고 전용 네임스페이스 정리가 성공한 뒤 kind를 삭제한다. API 조회 또는 식별자 대조가 실패하면 해당 클러스터와 기록을 남긴다.

`cleanup.sh`는 시작 시 기록한 UID로 네임스페이스를 삭제한다. PV의 최종 상태도 보존하려면 정리 블록을 실행하기 전에 `kubectl --context "kind-$lab" get pv`로 확인한다. 호스트의 SQL·표본 파일은 보존한다. [실행 결과](../../test-results/worker-outage/2026-12-08-kind-colima.md)

[이미지와 빌드 캐시가 빈 Docker에서 다시 실행한 기록](../../test-results/2026-12-09-cold-kind.md)

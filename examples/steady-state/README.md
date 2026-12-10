# 입력 전후에 Fluss의 정상 상태 기록하기

빈 Fluss 로그 테이블의 같은 버킷에서 입력 전후 로그 끝 위치를 비교한다. 이벤트 여섯 건을 쓴 다음 새 Flink SQL 프로세스에서 같은 테이블을 읽고, 이벤트 ID와 본문을 입력 목록과 대조한다. 한 네임스페이스에 CoordinatorServer, TabletServer, ZooKeeper가 각각 하나 있다. 버킷과 복제본도 하나다.

## 실행 준비

Bash, Python 3, kubectl, Helm 3와 전용 네임스페이스를 생성·정리할 수 있는 Kubernetes 컨텍스트가 필요하다. Pod 상태·로그 및 `pods/exec`를 사용하는 권한과 해당 네임스페이스의 `pods/proxy`에 대한 GET 권한을 확인한다. 이 예제는 Kubernetes API를 통해 선택한 Pod의 9249번 포트를 읽는다. Fluss 메트릭을 외부에 공개하거나 Prometheus 서버를 설치하는 단계는 없다. 관찰 도구는 Python 표준 라이브러리를 쓴다.

이 장의 배포 스크립트는 클러스터 DNS 도메인이 `cluster.local`인 환경을 전제로 한다. 다른 도메인을 쓰려면 1장처럼 ZooKeeper 주소와 두 Fluss 서버의 광고 주소를 해당 도메인에 맞춰야 한다.

[1장 SQL 이미지](../first-deployment/README.md)를 준비한다. 일반 클러스터에서는 1장에서 게시한 이미지의 전체 주소를 설치기에도 전달한다. 같은 Bash에서 `export CLIENT_IMAGE="${client_image:?}"`를 실행한다. 단일 노드 kind에서는 다음과 같이 검증에 사용한 클라이언트 이미지를 적재할 수 있다. 클러스터 생성 절차와 독립 kubeconfig는 [부록](../../docs/kind.md)을 참조한다. 아래 명령은 저장소 루트에서 같은 Bash 세션으로 실행한다.

```bash
ctx=$(kubectl config current-context)
kubectl --context "$ctx" cluster-info
base=examples/steady-state
mkdir -p .local
out=$(mktemp -d "$PWD/.local/steady-state.XXXXXXXX")
```

### kind에 SQL 클라이언트 이미지 적재

`ctx`는 부록에서 만든 `kind-<클러스터 이름>` 컨텍스트다. 아래 명령은 이 컨텍스트의 노드 아키텍처를 읽어 이미지 저장에 사용한다. 임시 아카이브는 호스트에 약 800MiB의 공간을 사용한다.

```bash
export CLIENT_IMAGE=fluss-ops/flink-sql:2.3.0-fluss-1.0.0
bash examples/kind/load-image.sh "$ctx" "$CLIENT_IMAGE"
```

적재 도구는 선택한 컨텍스트와 현재 Docker 엔진에 있는 kind의 클러스터 UID를 대조한다. 적재에 실패하면 화면에 표시한 경로의 tar 파일이 남는다. 오류를 확인한 뒤 같은 클러스터에 다시 적재한다. 성공한 뒤에 설치 단계로 간다.

## 배포와 빈 테이블

[setup.sh](setup.sh)는 `fluss-baseline`을 새로 생성한다. 공식 차트 1.0.0에 [작은 환경 값](../helm/values-small.yaml)과 [메트릭 값](values.yaml)을 적용한다. 기본 비활성인 reporter를 `metrics.reporters: prometheus`로 켜고 Prometheus 포트는 차트 기본값인 9249를 사용한다. 차트는 CoordinatorServer와 TabletServer 각각에 메트릭용 headless Service를 생성한다. 설치 대기는 최대 4분이다. ZooKeeper와 SQL Client의 준비 대기는 각각 150초와 120초다. 전용 네임스페이스가 이미 존재하면 새 실행은 중지된다.

```bash
set -o pipefail
bash "$base/setup.sh" "$ctx" "$out" | tee "$out/setup.log"
k() { kubectl --context "$ctx" -n fluss-baseline "$@"; }
k get sts,svc,pods
bash "$base/session.sh" "$out" create 2>&1 | tee "$out/create-sql.log"
```

두 StatefulSet이 각각 `1/1`인지 확인한다. [생성 SQL](sql/create.sql)은 `ops.baseline_events`를 새로 만들며, 입력은 아직 없다. 세션마다 [연결 SQL](sql/connect.sql)을 붙여 독립된 Flink SQL Client를 기동하고 최대 150초 후 종료한다. SQL 출력의 오류 표시와 각 문장의 성공 여부를 확인한다. 예제의 SQL 파일은 순서대로 실행하고 `create`와 `write`는 각 한 번만 실행한다.

## 기준값, 쓰기, 두 번째 관찰

```bash
python3 "$base/observe.py" "$ctx" > "$out/before.json"
cat "$out/before.json"
```

[observe.py](observe.py)는 두 서버 Pod의 Ready, UID, 컨테이너 ID, 재시작 횟수와 Pod별 수집 시작·종료 시각(UTC)을 함께 기록한다. 샘플이 없으면 오류로 끝낸다. 테이블 직후라면 최대 60초 동안 다시 조회해 보고, 여전히 없으면 `create-sql.log`와 서버 준비 상태, reporter 설정을 확인한다. 빈 테이블의 로컬 시작·끝 offset이 모두 0인 것을 본 뒤 입력한다. `remoteLog`와 로컬 `log`를 구분한다. 이 실습의 대상은 `database="ops"`, `table="baseline_events"`, `bucket="0"`인 로컬 시계열이다.

```bash
bash "$base/session.sh" "$out" write 2>&1 | tee "$out/write.log"
python3 "$base/observe.py" "$ctx" > "$out/after.json"
cat "$out/after.json"
```

[입력 SQL](sql/write.sql)의 동기 INSERT가 완료됐다는 메시지를 확인한 뒤 같은 도구를 한 번 더 실행한다. 앞뒤 로그 끝 offset이 0과 6인지, 같은 프로세스와 전체 레이블 집합인지 대조한다. 등록된 TabletServer 수·오프라인 버킷 수, 리더·복제본·복제 부족 수를 함께 본다. `messagesInPerSecond`는 표본 시점의 이동 평균이므로 SQL 건수와 일치할 필요가 없다. 접근이 거부되면 사용 중인 컨텍스트와 `kubectl auth can-i get pods/proxy -n fluss-baseline --context "$ctx"`로 권한을 확인한다.

## 새 SQL 세션의 결과와 정리

```bash
bash "$base/session.sh" "$out" read 2>&1 | tee "$out/read.log"
python3 "$base/verify.py" "$out"
```

[조회 SQL](sql/read.sql)은 같은 SQL Pod의 **새 프로세스** 안에서 유한 배치로 전체 행을 읽고 ID로 정렬한다. [검증기](verify.py)는 입력 전후의 메트릭과 사용자 SQL 출력을 읽는다. 두 열 `event_id`·`note`와 표 종료 건수를 확인한다. 샘플 ID 601~606과 각각의 본문을 전수 대조하고 누락·중복·예상 밖의 행을 거부한다. 잘못된 중복 입력이 있으면 로그를 보존하고 전용 네임스페이스를 정리한 뒤 빈 환경에서 시작한다. `underReplicated`는 각 TabletServer가 리더인 온라인 버킷 중 ISR 수가 복제 계수보다 작은 버킷을 센다. 팔로워만 맡은 서버에서도 0이 나올 수 있다. 이 실행의 단일 복제본에서 얻은 0은 팔로워의 동기화나 장애 전환을 보여주지 않는다.

```bash
k get pods,sts,svc -o wide > "$out/deployment.txt"
```

```bash
bash examples/first-deployment/collect-logs.sh "$ctx" fluss-baseline "$out" \
  coordinator-server-0 tablet-server-0 &&
  echo '모든 Pod 로그 저장 완료'
```

수집할 때마다 새 디렉터리가 생긴다. 일부 Pod의 로그를 받지 못하면 그 디렉터리의 `.err`를 읽고 수집 명령만 다시 실행한다. 필요한 기록을 확보한 뒤 다음 블록으로 네임스페이스를 삭제한다.

```bash
bash "$base/cleanup.sh" "$out"
```

정리 도구는 컨텍스트·네임스페이스 UID를 대조한 뒤 이 네임스페이스와 임시 저장 데이터를 삭제한다. 직접 만든 전용 kind는 부록 절차로 제거한다. 호스트의 SQL 출력과 JSON 관찰 기록은 보존한다. [실행 기록](../../test-results/steady-state/2026-12-08-kind-colima.md)

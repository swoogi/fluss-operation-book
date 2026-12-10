# 새 테이블의 기본 버킷 수 변경하기

공식 차트의 `configurationOverrides.default.bucket.number`를 1에서 3으로 바꾸고 다시 1로 돌린다. 매 단계에서 Flink SQL로 CoordinatorServer가 돌려주는 설정을 읽고, 버킷 수를 생략한 로그 테이블을 만들어 실제 버킷 수를 비교한다. 변경 전 테이블에 쓴 행과 변경 후 두 테이블에 추가한 행을 별도의 SQL 세션으로 읽는다.

## 실행 준비

저장소 루트의 Bash 세션에서 시작한다. Bash, kubectl, Helm 3, Python 3, 기본 StorageClass, 전용 네임스페이스 생성·삭제와 Pod 실행 권한이 필요하다. 단일 노드 kind에서는 [부록](../../docs/kind.md)의 별도 kubeconfig를 사용하고 [1장](../first-deployment/README.md)의 Flink SQL 이미지를 적재한다. 최초 표본은 4 CPU·8GiB의 단일 노드 kind에서, UID 교정 후 표본은 3 CPU·6GiB Colima의 세 워커 kind에서 수집했다. 출처 열을 추가한 조회는 3 CPU·5GiB Colima의 단일 노드에서 실행했다. 호스트에 여는 서비스 포트는 없다. 전용 네임스페이스는 `fluss-config`다.

```bash
set -euo pipefail
ctx=$(kubectl config current-context)
kubectl --context "$ctx" cluster-info
base=examples/config-change
mkdir -p .local
out=$(mktemp -d "$PWD/.local/config-change.XXXXXXXX")
```

### kind에 SQL 클라이언트 이미지 적재

이 장의 설치·설정 변경 스크립트는 클러스터 DNS 도메인이 `cluster.local`인 환경을 전제로 한다. 다른 도메인을 쓰려면 1장처럼 ZooKeeper 주소와 두 Fluss 서버의 광고 주소를 해당 도메인에 맞춰야 한다.

`ctx`는 부록에서 만든 `kind-<클러스터 이름>` 컨텍스트다. 아래 명령은 이 컨텍스트의 노드 아키텍처를 읽어 1장의 이미지를 저장하고 적재한다. 일반 클러스터에서는 1장에서 게시한 이미지의 전체 주소를 같은 Bash에서 `export CLIENT_IMAGE="${client_image:?}"`로 내보내고 적재 블록을 건너뛴다.

```bash
export CLIENT_IMAGE=fluss-ops/flink-sql:2.3.0-fluss-1.0.0
bash examples/kind/load-image.sh "$ctx" "$CLIENT_IMAGE"
```

적재 도구는 선택한 컨텍스트와 현재 Docker 엔진에 있는 kind의 클러스터 UID를 대조한다. 적재에 실패하면 화면에 표시한 경로의 tar 파일이 남는다. 오류를 확인한 뒤 같은 클러스터에 다시 적재한다. 성공한 뒤에 설치 단계로 간다.

## 기본값 1로 시작

[배포](setup.sh)는 이전 장의 [Helm 값](../helm/values-small.yaml), [TabletServer PVC](../tablet-pvc/values-pvc.yaml), [이 장의 시작 값](one.yaml)을 적용한다. 같은 이름의 네임스페이스가 있으면 중단한다. ZooKeeper는 150초, Fluss는 4분, SQL Pod는 120초 이내에 준비되어야 한다.

```bash
bash "$base/setup.sh" "$ctx" "$out" | tee "$out/setup.log"
bash "$base/session.sh" "$out" baseline
bash "$base/observe.sh" "$out" original_events | tee "$out/01-before.txt"
```

`original_events`의 테이블 ID와 버킷 수, SQL 행 `701, before`를 확인한다. [세션 도구](session.sh)는 실행할 때마다 새 SQL Client 프로세스를 띄우며 각 호출의 제한 시간은 150초다. `baseline`, `pending`, `changed`, `restored`는 각각 테이블도 만든다. 같은 단계의 DDL이나 INSERT를 반복하면 중복 또는 오류가 발생한다. [관찰 도구](observe.sh)는 지정한 테이블의 ZooKeeper 메타데이터와 Fluss Pod, Helm 상태만 읽는다.

## 3을 배포하고 CoordinatorServer를 교체

```bash
bash "$base/change.sh" "$out" stage-three
bash "$base/session.sh" "$out" pending
bash "$base/observe.sh" "$out" original_events pending_events |
  tee "$out/02-pending.txt"
```

변경 도구는 시작할 때 기록한 UID를 다시 조회한 UID와 대조한다. UID가 달라지거나 조회에 실패하면 Helm 요청 전에 중단한다. Helm upgrade 뒤 ConfigMap은 3이다. 두 서버 Pod의 UID와 시작 시각을 비교하고, `pending_events`에서 사용한 기본값을 읽는다. 그다음 단일 CoordinatorServer를 교체한다. 서비스 중단을 허용하는 이 실습 네임스페이스에서만 실행한다.

```bash
bash "$base/change.sh" "$out" restart
bash "$base/session.sh" "$out" changed
bash "$base/observe.sh" "$out" original_events pending_events changed_events |
  tee "$out/03-changed.txt"
bash "$base/session.sh" "$out" write
bash "$base/session.sh" "$out" read | tee "$out/read-three.log"
```

새 CoordinatorServer의 UID와 `INITIAL_SERVER_CONFIG` 값 3을 확인한다. 기존 테이블 두 개의 버킷 수는 각각 1, `changed_events`는 3이다. 기존 테이블에 702를 쓰고 새 테이블에 703을 쓴 뒤 별도 세션으로 읽는다. 조회는 각 SELECT에 `source_table`을 붙이므로 701·702가 `original_events`에서, 703이 `changed_events`에서 나왔는지 확인할 수 있다. `read-three.log`를 보존한다.

## 첫 리비전 복원과 정리

```bash
bash "$base/change.sh" "$out" rollback
bash "$base/observe.sh" "$out" | tee "$out/04-rolled.txt"
bash "$base/change.sh" "$out" restart
bash "$base/session.sh" "$out" restored
bash "$base/observe.sh" "$out" original_events pending_events \
  changed_events restored_events | tee "$out/05-restored.txt"
bash "$base/session.sh" "$out" read | tee "$out/read-one.log"
python3 "$base/verify.py" "$out"
```

이 실습에서는 새 네임스페이스에서 시작했으므로 복귀 대상이 리비전 1이다. 되돌린 후 만든 `restored_events`에서 버킷 하나를 확인한다. [검증기](verify.py)는 각 이름의 테이블 ID가 첫 관찰부터 유지됐고 이름 간 ID가 겹치지 않는지 확인한다. 각 단계에서 서버가 돌려준 설정 표를 끝까지 읽고, 기본 버킷 수와 출처가 한 행으로 나왔는지 확인한다. 단계별 버킷 수·설정·프로세스 식별 정보와 두 번의 새 세션에서 반환된 출처·ID·내용도 비교한다. 출처 열이 없는 12월 8일 기록은 `--legacy-combined`로 합산 행까지만 판정한다. `[ERROR]`가 보이면 SQL 로그를, 교체 후 준비 대기(180초)가 만료되면 `kubectl describe pod`와 컨테이너 로그를 확인한다. SQL Client에서는 `get_cluster_configs('default.bucket.number')`처럼 위치 인자를 사용한다.

```bash
bash examples/first-deployment/collect-logs.sh "$ctx" fluss-config "$out" \
  coordinator-server-0 tablet-server-0 &&
  echo '모든 Pod 로그 저장 완료'
```

수집할 때마다 새 디렉터리가 생긴다. 일부 Pod의 로그를 받지 못하면 그 디렉터리의 `.err`를 읽고 수집 명령만 다시 실행한다. 필요한 기록을 확보한 뒤 다음 블록으로 네임스페이스를 삭제한다.

```bash
bash "$base/cleanup.sh" "$out"
```

정리 도구는 시작할 때 기록한 컨텍스트와 UID에 맞는 전용 네임스페이스를 삭제한다. 이 네임스페이스의 테이블·PVC도 함께 정리되며 호스트 기록은 남는다. 실습을 위해 만든 kind는 부록의 정리 절차로 제거한다. [실행 기록](../../test-results/config-change/2026-12-08-kind-colima.md) · [UID 거부와 원복 재실행](../../test-results/config-change/2026-12-08-kind-quality.md) · [테이블 ID와 출처별 행 재실행](../../test-results/middle-editorial-2026-12-09.md)

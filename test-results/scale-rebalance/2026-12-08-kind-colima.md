# TabletServer 증설과 기존 버킷 재배치

2026-12-08 KST · macOS/Colima에서 에이전트 실행 · 저자 검토 대기

## 환경

| 항목 | 값 |
|---|---|
| 호스트·엔진 | macOS 27.0.1 arm64, Colima 0.10.3, Docker Engine 28.4.0 aarch64, 4 CPU·8GiB(엔진 보고 8309272576바이트) |
| Kubernetes | kind 0.33.0, 컨트롤 플레인 1대와 워커 3대, 네임스페이스 `fluss-scale`, Helm 3.18.6, kubectl 1.36.4 |
| 클러스터 구성 | Fluss 1.0.0 정식 차트와 이미지, ZooKeeper 3.9.2, StatefulSet에 워커별 필수 anti-affinity와 TabletServer당 1Gi PVC |
| 클라이언트 | Flink 2.3.0·Java 17·Fluss 1.0.0 커넥터가 들어 있는 1장 이미지, 로컬 배치 SQL 실행, 병렬도 1, 동기 쓰기 |
| 관찰 단위 | 전용 Fluss의 비파티션 Log Table `ops.scale_events`, 버킷 0~5, 복제 계수 2 |

배포에 [4장의 워커 배치 값](../../examples/worker-placement/values.yaml)과 [2장의 PVC 값](../../examples/tablet-pvc/values-pvc.yaml)을 함께 적용했다. 코디네이터와 ZooKeeper는 실습용 임시 저장소를 썼다. 노드와 같은 linux/arm64 플랫폼의 세 이미지를 tar로 저장해 워커 셋에 적재했다. [실습 예제와 전체 실행 명령](../../examples/scale-rebalance/README.md)

노드 서버 버전은 v1.36.4, SQL 클라이언트는 Flink 2.3.0(c0f8d1a), OpenJDK 17.0.20.1이었다. StorageClass `standard`는 `rancher.io/local-path`, `WaitForFirstConsumer`, 회수 정책 `Delete`였다. 원격 객체 저장소는 사용하지 않았다. [도구 버전과 이미지 ID](2026-12-08-kind-colima/versions.txt) · [Helm 두 리비전](2026-12-08-kind-colima/helm-history.txt)

## 증설과 등록

처음 `tablet.numberOfReplicas=2`로 배포한 뒤 버킷 6개·복제 계수 2의 테이블을 만들었다. ConfigMap의 [서버 기본 복제 계수](2026-12-08-kind-colima/default-replication.txt)는 3이고 실습 테이블은 생성 SQL에서 2를 명시했다. 배포 후 [두 서버·두 PVC](2026-12-08-kind-colima/objects-before.txt), 같은 차트를 업그레이드한 후 [세 서버·세 PVC](2026-12-08-kind-colima/objects-registered.txt)를 확인했다. 노드 이름 접두사는 `fluss-scale-125614-`이다.

| 서버 ID | Pod | 워커 접미사 | 첫 관찰 → 등록 직후 → 작업 완료 후 복제본 수(실제 리더 수) |
|---:|---|---|---|
| 0 | tablet-server-0 | worker | 6(3) → 6(3) → 4(3) |
| 1 | tablet-server-1 | worker3 | 6(3) → 6(3) → 5(3) |
| 2 | tablet-server-2 | worker2 | 미등록 → 0(0) → 3(0) |

관찰 시각(UTC)은 [증설 전](2026-12-08-kind-colima/placement-before.json) 04:02:53~04:03:01, [등록 직후](2026-12-08-kind-colima/placement-registered.json) 04:03:28~04:03:38, [재배치 완료 후](2026-12-08-kind-colima/placement-after.json) 04:04:12~04:04:20이었다. 세 스냅숏에서 테이블 ID는 0이었다. 기존 Pod UID는 유지됐고 관찰 당시 TabletServer가 모두 Ready, 컨테이너 재시작 0이었다.

| 버킷 | 증설 전 할당 | 등록 직후 할당 | 완료 후 할당 | 완료 후 리더 | 완료 후 ISR |
|---:|---|---|---|---:|---|
| 0 | 1, 0 | 1, 0 | 1, 0 | 1 | 1, 0 |
| 1 | 0, 1 | 0, 1 | 0, 1 | 0 | 0, 1 |
| 2 | 1, 0 | 1, 0 | 1, 2 | 1 | 1, 2 |
| 3 | 0, 1 | 0, 1 | 0, 1 | 0 | 0, 1 |
| 4 | 1, 0 | 1, 0 | 1, 2 | 1 | 1, 2 |
| 5 | 0, 1 | 0, 1 | 2, 0 | 0 | 0, 2 |

등록 전후 버킷별 실제 리더와 ISR도 동일했다. 모든 관찰에서 서로 다른 워커에 복제본이 두 개씩 있었고, 버킷마다 할당 집합과 ISR 집합이 일치했으며 리더는 그 집합에 들었다. [배치 판정 출력](2026-12-08-kind-colima/check.txt)

## 작업 ID와 실제 리더

[요청의 실제 출력](2026-12-08-kind-colima/rebalance.txt)이 반환한 ID는 `c39bdb0a-512c-4f3e-b668-5eacbe3a0705`였다. [첫 상태 조회](2026-12-08-kind-colima/status.txt)는 `COMPLETED`, `100%`를 반환했다. 계획의 `progress_for_buckets`에는 버킷 5·4·2가 기록됐다. [코디네이터의 진행 기록](2026-12-08-kind-colima/rebalance-events.txt)에서 미완료/완료 건수는 2/1 → 1/2 → 0/3이었다. 서버 로그에 기록된 재배치 소요는 795ms였다. 클라이언트 측 시간과 측정 시작점이 다르다.

버킷 5의 계획은 `original_leader=0`, `new_leader=2`, `origin_replicas=[0,1]`, `new_replicas=[2,0]`이었다. 실제 할당은 [2, 0]으로 바뀌었으나 실제 리더는 0이었다. 코디네이터 로그에는 새 복제본이 따라잡았고 현재 리더 0이 새 할당에도 포함돼 살아 있다는 기록이 있다. 최종 쓰기·읽기 뒤 [추가 관찰](2026-12-08-kind-colima/placement-recheck.json)도 수행했다(04:04:52~04:05:01 UTC, 첫 완료 관찰이 끝난 뒤 32초 후 시작). 서버·할당·리더·ISR이 첫 완료 관찰과 모두 일치했다. 이후 장기적인 리더 분포는 측정하지 않았다. [프로시저 명세](https://github.com/apache/fluss/blob/v1.0.0/website/docs/engine-flink/procedures.md#rebalance)

## SQL 입출력과 경과시간

매번 새 프로세스를 실행했다. 동기 INSERT가 성공한 뒤 새 SQL Client에서 같은 `SELECT event_id, note FROM ops.scale_events ORDER BY event_id`를 실행했다. 같은 시점의 쓰기/조회 간 세션을 공유하지 않았다. 색 코드와 줄 끝 공백을 제거한 실제 출력을 첨부했다.

| 단계 | 쓰기 완료와 벽시계 | 조회 ID와 벽시계 | SQL Client가 조회 결과에 표시한 시간 |
|---|---|---|---:|
| 증설 전 | [801, 11.02초](2026-12-08-kind-colima/write-before.txt) | [801, 10.69초](2026-12-08-kind-colima/read-before.txt) | 4.67초 |
| 서버 등록 직후 | [802, 11.03초](2026-12-08-kind-colima/write-registered.txt) | [801·802, 10.28초](2026-12-08-kind-colima/read-registered.txt) | 4.20초 |
| 재배치 완료 후 | [803, 10.06초](2026-12-08-kind-colima/write-after.txt) | [801·802·803, 9.86초](2026-12-08-kind-colima/read-after.txt) | 4.14초 |

벽시계 값은 kubectl exec와 클라이언트·로컬 실행 환경의 시작부터 종료까지 잰 단일 표본이다. 세 쿼리가 기대한 행 및 메모를 순서대로 각각 한 번 반환했음을 [출력 대조](2026-12-08-kind-colima/sql-check.txt)로 확인했다. 재배치 실행 중의 무중단 여부, 장시간 지연 분포, 여섯 버킷 모두에 비어 있지 않은 데이터가 있었는지는 측정하지 않았다.

## 정리와 실행 범위

마지막 서버 로그를 저장하고 기록한 UID로 실습 네임스페이스를 삭제했다. 해당 PVC가 사용한 PV 세 개의 회수, 전용 kind 컨트롤 플레인·워커 세 대 삭제, 해당 클러스터 라벨의 Docker 컨테이너가 남지 않았음을 확인했다. [정리 출력](2026-12-08-kind-colima/cleanup.txt)

이 실행에서 예제 명령의 실패는 없었다. Windows/WSL2, 다른 CSI 드라이버와 여러 물리 호스트에 걸친 실제 배포는 별도 검증 범위다.

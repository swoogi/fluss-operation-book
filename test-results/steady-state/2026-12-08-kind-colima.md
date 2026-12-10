# 정상 상태의 입력 전후 메트릭과 새 SQL 조회

2026-12-08 KST · macOS/Colima에서 에이전트 실행 · 저자 검토 대기

## 환경과 수집 범위

| 항목 | 실행 환경 |
|---|---|
| 호스트·가상 머신 | macOS 27.0.1 arm64, Colima 0.10.3, Docker Engine 28.4.0 aarch64, 4 CPU·8GiB(엔진 보고 8309272576바이트) |
| Kubernetes | kind 0.33.0, 노드·kubectl v1.36.4, Helm v3.18.6. 전용 단일 노드 `fluss-steady-122542`, 네임스페이스 `fluss-baseline`, 릴리스 `fluss` |
| 서버·클라이언트 | 정식 Helm 차트·Fluss 1.0.0, 단일 CoordinatorServer·TabletServer, ZooKeeper 3.9.2. Flink 2.3.0·Java 17·Fluss 1.0.0 커넥터. SQL 작업은 같은 Pod에서 실행할 때마다 독립 프로세스 |
| 입력과 저장소 | `ops.baseline_events` 비파티션 로그 테이블, 버킷 1개·복제 계수 1, 실습 전용 임시 볼륨. 외부 입력기·RustFS·Prometheus 수집 서버 없음 |
| 메트릭 | 차트 최상위 `metrics.reporters: prometheus`, `metrics.prometheus.port: 9249`. API 서버의 Pod proxy로 두 Pod의 `/metrics` 수집. 표본별 UID·컨테이너 ID·재시작 수를 함께 저장 |

노드가 실행한 Fluss 이미지 digest는 `sha256:ff461b45438033da4fd1c2556d3f978f3603bb3632fe075c2bd57388339a58cb`, Flink SQL 이미지는 `sha256:4df0804bc15ae86793c95cbe91b0c0eba9bf23811bcfc3658d8107c721e7993e`였다. [실행 절차와 설정](../../examples/steady-state/README.md)

최초의 `configurationOverrides.metrics.reporters` 값은 차트 렌더 단계에서 다음 오류를 반환했다. 빈 실습 네임스페이스를 정리하고, 차트가 제공하는 `metrics` 아래의 두 키로 다시 설치해 `deployed`와 각 서버 StatefulSet `1/1`을 확인했다.

```output
metrics.reporters must be set via metrics.reporters in values.yaml, not via configurationOverrides
```

## 두 관찰과 실제 반환 행

테이블 생성 완료 뒤 첫 관찰, 여섯 행을 한 번만 쓰고 동기 INSERT 완료 직후 두 번째 관찰, 새 SQL Client에서 유한 배치 조회를 차례로 진행했다. TabletServer 수집 시작은 KST 12:29:11.213과 12:29:21.426, CoordinatorServer는 12:29:11.064와 12:29:21.290이었다. UTC로 저장한 시작·종료 시각과 모든 레이블은 [입력 전 표본](2026-12-08-kind-colima/before.json)과 [입력 후 표본](2026-12-08-kind-colima/after.json)에 있다. 서버 두 대는 차례로 수집했다.

| 시계열 | 입력 전 | 입력 후 |
|---|---:|---:|
| `fluss_coordinator_activeTabletServerCount` | 1 | 1 |
| `fluss_coordinator_offlineBucketCount` | 0 | 0 |
| `fluss_tabletserver_leaderCount` | 1 | 1 |
| `fluss_tabletserver_replicaCount` | 1 | 1 |
| `fluss_tabletserver_underReplicated` | 0 | 0 |
| `fluss_tabletserver_table_bucket_log_startOffset` | 0 | 0 |
| `fluss_tabletserver_table_bucket_log_endOffset` | 0 | 6 |
| `fluss_tabletserver_table_messagesInPerSecond` (메시지/초) | 0.0 | 0.1 |

오프셋의 레이블은 `cluster_id=fluss`, `server_id=0`, `host=10.244.0.8`, `database=ops`, `table=baseline_events`, `bucket=0`, 빈 `partition`·`rack`이었다. 테이블 유입률은 `tablet_type=log`인 테이블 단위 시계열이다. 두 관찰 모두 TabletServer UID는 `2038cf85-a07f-4351-87ea-5902e7f19179`, CoordinatorServer UID는 `b17af94d-0a67-4b8a-bb6c-c9e607cefa25`였다. 각 서버의 컨테이너 ID가 같고 Ready=true, 재시작 0이었다. `endOffset`은 로컬 로그의 다음 위치를 나타내는 gauge다. `messagesInPerSecond`의 60초 평균은 수집 시점에 따라 달라진다. [Fluss LogTablet](https://github.com/apache/fluss/blob/v1.0.0/fluss-server/src/main/java/org/apache/fluss/server/log/LogTablet.java) · [LocalLog](https://github.com/apache/fluss/blob/v1.0.0/fluss-server/src/main/java/org/apache/fluss/server/log/LocalLog.java) · [MeterView](https://github.com/apache/fluss/blob/v1.0.0/fluss-common/src/main/java/org/apache/fluss/metrics/MeterView.java)

[생성 SQL 출력](2026-12-08-kind-colima/create-sql.log)에서 테이블 생성을, [쓰기 SQL 출력](2026-12-08-kind-colima/write.log)에서 `Complete execution of the SQL update statement.`를 확인했다. [새 세션의 실제 출력](2026-12-08-kind-colima/read.log)은 아래 여섯 행을 반환했다. 첨부한 SQL 출력은 터미널 색 코드와 프롬프트 맨 끝의 공백을 제거했다.

```output
| event_id |       note |
|      601 | sample-601 |
|      602 | sample-602 |
|      603 | sample-603 |
|      604 | sample-604 |
|      605 | sample-605 |
|      606 | sample-606 |
6 rows in set (4.20 seconds)
```

조회 후 별도로 4장의 읽기 전용 ZooKeeper 절차를 사용했다. 테이블 ID 0의 버킷 0은 `leader=0`, `isr=[0]`였다. 입력 전후의 표는 Prometheus endpoint에서 읽은 값이며, 이 추가 조회는 SQL 종료 후의 버킷 상태다.

## 재검증과 정리

아래 검증기는 리포지토리에 남긴 표본과 SQL 출력을 읽는다. 정상 판정에는 같은 프로세스·같은 레이블 집합, 오프셋 변화, 고정된 여섯 ID와 본문이 필요하다. `messagesInPerSecond`에 고정 합격값을 두지 않았다.

```bash
python3 examples/steady-state/verify.py \
  test-results/steady-state/2026-12-08-kind-colima
```

```output
same_processes=yes same_labels=yes
local_end_offset=0->6 delta=6
table_messages_per_second=0.0->0.1
rows=6 event_ids=601..606 notes_match=yes
```

서버 로그와 Kubernetes 리소스 목록을 호스트에 보존한 뒤 `cleanup.sh`로 실습 네임스페이스의 삭제를 확인했다. 전용 kind 제거 뒤 해당 클러스터 라벨을 가진 노드 컨테이너는 0개였다. 이번 결과의 적용 범위는 단일 VM·단일 버킷·단일 서버 복제본의 유한 입력이다. 장시간 부하, 복제 지연과 장애 복구, WSL 2는 후속 조건에서 검증한다.

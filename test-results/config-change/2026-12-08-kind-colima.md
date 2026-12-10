# 기본 버킷 수 변경과 원복 검증

2026-12-08, macOS arm64, Colima 4 CPU/8GiB. 단일 노드 kind v0.33.0(`kindest/node:v1.36.4`), Kubernetes·kubectl v1.36.4, Helm v3.18.6, 공식 Fluss 차트·서버 이미지 1.0.0, ZooKeeper 3.9.2, Flink 2.3.0과 Fluss 1.0.0 커넥터. 독립 kubeconfig와 전용 네임스페이스 `fluss-config`에서 실행했다. CoordinatorServer·TabletServer 각 1개, TabletServer PVC 1Gi(`standard`, RWO), 복제 계수 1이다. [실습 절차](../../examples/config-change/README.md) · [실측 출력 발췌](2026-12-08-observations.txt)

## 단계별 구성

시각은 관찰 도구가 읽기를 시작한 UTC다. SQL 반환값의 출처는 네 번 모두 `INITIAL_SERVER_CONFIG`였다. 실제 버킷 수는 파티션 없는 로그 테이블의 ZooKeeper 메타데이터에서 읽은 `bucket_count`다. SQL 조회와 테이블 생성은 해당 행의 관찰 전에 실행했다.

| 시각 | 작업 | Helm 리비전 | ConfigMap | SQL 반환값 | 테이블 ID와 버킷 수 |
|---|---|---:|---:|---:|---|
| 03:57:35 | 설치, 기준 행 쓰기 | 1 | 1 | 1 | original 1번=1 |
| 03:57:44 | upgrade 후 테이블 생성 | 2 | 3 | 1 | original 1번=1, pending 2번=1 |
| 03:58:10 | Coordinator 교체 후 테이블 생성 | 2 | 3 | 3 | 앞의 두 테이블=1, changed 3번=3 |
| 03:58:38 | 첫 리비전으로 rollback | 3 | 1 | 수집하지 않음 | 이 시점에는 메타데이터 미수집 |
| 03:59:03 | Coordinator 재교체 후 테이블 생성 | 3 | 1 | 1 | original=1, pending=1, changed=3, restored 4번=1 |

각 행의 `original`, `pending`, `changed`, `restored`는 각각 `ops.original_events`, `ops.pending_events`, `ops.changed_events`, `ops.restored_events`를 뜻한다. 모든 CREATE TABLE에서 `bucket.num`을 생략했다. `helm history`의 마지막 행은 `3 / deployed / Rollback to 1`이었다.

| Pod | 사용된 구간 | 전체 UID | 컨테이너 시작 UTC |
|---|---|---|---|
| coordinator-server-0 | 설치, upgrade 직후 | `f16f1367-06bd-4328-9780-2b3fbf9dbf97` | 03:55:53 |
| coordinator-server-0 | 첫 교체 후, rollback 직후 | `c443f21b-c4e9-48ae-8045-186bba7a3e40` | 03:57:52 |
| coordinator-server-0 | 두 번째 교체 후 | `709a5749-6247-41f9-9234-f6ed105eb580` | 03:58:44 |
| tablet-server-0 | 모든 관찰 시점 | `0cb8e998-be05-409f-9b06-65f7bb9a85d1` | 03:55:57 |

각 Pod 내부 컨테이너의 재시작 횟수는 모든 표본에서 0이었다. 두 번의 CoordinatorServer 교체는 Pod UID와 컨테이너 시작 시각의 변화로 확인했다. 동일한 TabletServer 프로세스에서 쓰기와 읽기가 성공했다. TabletServer 자체에서 이 설정을 다시 읽었는지, 서버 중단 시간, 다중 CoordinatorServer의 가용성, PVC 재연결·장애 복구는 측정하지 않았다.

## 데이터 확인

기준 입력·조회는 `(701, before)` 한 행이었다. `changed_events` 생성 후 기존 테이블에 `(702, after-change)`, 새 테이블에 `(703, three-buckets)`를 썼다. 클라이언트는 동기 배치로 각 INSERT를 완료했다. 별도 프로세스에서 두 테이블을 UNION ALL한 다음 ID로 정렬했다.

| 조회 세션 | 행 수 | 정확한 결과 | SQL Client 표시 시간 |
|---|---:|---|---:|
| 변경 적용 후 | 3 | (701, before), (702, after-change), (703, three-buckets) | 6.34초 |
| 원복 적용 후 | 3 | (701, before), (702, after-change), (703, three-buckets) | 6.31초 |

각 시점의 출력 행, 버킷 수, 서버와 ConfigMap 값을 예제 검증기로 대조했다. 조회 시간은 위 실행의 SQL Client 출력이다. 성능 시험은 수행하지 않았다.

검증 후 시작 시 기록한 UID로 네임스페이스를 확인하고 삭제했다. 전용 kind 클러스터 `fluss-config-125339` 삭제 후 클러스터 레이블로 조회한 잔여 노드 컨테이너는 0개였다.

## 실행하면서 발견한 사항

초기 시도에서 Flink 2.3.0 SQL Client가 `get_cluster_configs(config_keys => 'default.bucket.number')`를 `Unsupported function signature. Function must not be overloaded or use varargs.`로 거부했다. 위치 인자 `get_cluster_configs('default.bucket.number')`는 정상 동작했다. 최초 시도의 전용 테이블과 데이터베이스를 지우고 수정된 위치 인자로 기준 테이블 생성부터 다시 실행했다. 그래서 본 실행의 첫 테이블 ID는 1이다. [프로시저의 공식 문법](https://github.com/apache/fluss/blob/v1.0.0/website/docs/engine-flink/procedures.md#get_cluster_configs)

`default.bucket.number`의 기본값과 적용 대상은 릴리스 태그의 설정 정의에서 확인했다. 같은 태그의 운영 문서가 열거하는 동적 변경 대상에 이 키가 없으며, 차트의 서버 Pod 템플릿은 고정된 이름의 ConfigMap을 마운트한다. WSL2 및 다중 노드 환경은 이번 실측에 포함하지 않았다. [1.0.0 설정 정의](https://github.com/apache/fluss/blob/v1.0.0/fluss-common/src/main/java/org/apache/fluss/config/ConfigOptions.java) · [1.0.0 운영 문서](https://github.com/apache/fluss/blob/v1.0.0/website/docs/maintenance/operations/updating-configs.md) · [공식 차트](https://downloads.apache.org/fluss/helm-chart/1.0.0/fluss-1.0.0.tgz)

UID 보호 경로는 [별도의 세 워커 kind 재실행](2026-12-08-kind-quality.md)에서 확인했다. 위 실행의 다섯 관찰 표본과 SQL 출력은 [단계별 입력 디렉터리](2026-12-08-kind-colima/)에 보관했다. 저장소 루트에서 아래 명령으로 UID, 버킷 수, 새 세션의 행을 다시 대조한다.

```bash
python3 examples/config-change/verify.py --legacy-combined \
  test-results/config-change/2026-12-08-kind-colima
```

당시 SQL 출력에는 출처 테이블 열이 없다. 위 명령은 표본의 테이블 ID 유지와 합산 행을 대조한다. 테이블별 행은 [출처를 기록한 재실행](../middle-editorial-2026-12-09.md)에서 확인할 수 있다.

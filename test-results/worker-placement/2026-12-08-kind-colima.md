# 워커·서버 등록·버킷 리더와 ISR 대조

2026-12-08 KST · 에이전트 실행 · 저자 검토 대기

## 실행 조건

| 항목 | 관찰값 |
|---|---|
| 호스트·VM | macOS 27.0.1 arm64, Colima 0.10.3, Docker Engine 28.4.0 linux/arm64. VM 4 CPU·8GiB, 엔진 보고 8309272576바이트 |
| 클러스터 | kind v0.33.0, Kubernetes·kubectl v1.36.4. 전용 `fluss-place-120648`, control-plane 1개와 worker 3개. 노드 이미지 digest `sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed` |
| 배포 | 네임스페이스 `fluss-placement`, Helm v3.18.6, 릴리스 `fluss`, 차트·appVersion 1.0.0. 공식 차트 패키지 SHA-256 `5a4564881913819a341150fe014cd9aaa9996c42e00a50bd7b5d32f7a440b7ce` |
| 프로세스 | ZooKeeper 3.9.2, Fluss 1.0.0, 1장의 Flink SQL 2.3.0·Java 17·Fluss 커넥터 1.0.0 이미지 |
| 배치 규칙 | [Helm 설정](../../examples/worker-placement/values.yaml), TabletServer 3개에 hostname 기준 필수 anti-affinity. CoordinatorServer 1개, 단일 ZooKeeper, Fluss 저장소는 임시 볼륨 |
| 테이블 | [생성·입력 SQL](../../examples/worker-placement/sql/create-and-write.sql), `ops.placement_probe`, ID 0, 비파티션 로그 테이블. 버킷 3개, 테이블 복제 계수 2 |

## 실제 출력

릴리스 상태 `deployed`, 두 StatefulSet Ready는 `coordinator-server 1/1`, `tablet-server 3/3`이었다. 각 Fluss Pod의 조회 시점 재시작 횟수는 0이었다. 등록 데이터의 `CLIENT` DNS에서 Pod 이름을 읽고 kubectl의 노드와 연결했다. 예를 들어 ID 0의 리스너는 `CLIENT://tablet-server-0.tablet-server-hs.fluss-placement.svc.cluster.local:9124`였다. 다음 [관찰 도구](../../examples/worker-placement/observe.py)의 출력은 종료 코드 0을 반환했다.

```output
coordinator-server-0 fluss-place-120648-worker
server_id  pod  node
0 tablet-server-0 fluss-place-120648-worker3
1 tablet-server-1 fluss-place-120648-worker2
2 tablet-server-2 fluss-place-120648-worker
table_id=0 buckets=3
bucket  leader  replicas  isr  distinct_workers
0 2 [2, 1] [2, 1] 2
1 1 [1, 0] [1, 0] 2
2 0 [0, 2] [0, 2] 2
```

ZooKeeper에서 읽은 테이블 할당 원본은 아래와 같다. 테이블 이름으로 조회한 등록 레코드는 `table_id: 0`, `bucket_count: 3`, `table.replication.factor: "2"`였다.

```json
{"version":1,"buckets":{"0":[2,1],"1":[1,0],"2":[0,2]}}
```

버킷 0의 별도 `leader_isr` 레코드는 `leader=2`, `isr=[2,1]`였다. 버킷 1과 2의 상태도 각각 조회했다. 할당 집합과 ISR이 일치하는지, 리더가 ISR에 속하는지, 각 복제본이 서로 다른 워커로 연결되는지를 모든 버킷에서 확인했다. SQL 쓰기에 `Complete execution of the SQL update statement.`가 표시됐고 [새 세션의 조회](../../examples/worker-placement/sql/read.sql)는 다음 한 행을 반환했다.

```output
+----------+--------------+
| event_id |         note |
+----------+--------------+
|      101 | worker-check |
+----------+--------------+
1 row in set (4.74 seconds)
```

## 준비 중 복구와 정리

호스트에 보관한 여러 이미지를 한 번에 `kind load docker-image`로 가져올 때 containerd가 특정 이미지 digest를 찾지 못했다. SQL Pod는 이미지가 준비되기 전 `ErrImagePull`을 보였다. 서버 이미지는 노드에서 레지스트리로부터 가져왔고, 로컬 SQL 이미지는 `docker save --platform linux/arm64`로 저장한 뒤 선택된 worker2에 `kind load image-archive`로 적재했다. 이후 SQL Pod가 Ready가 됐다. 재현 안내에는 예약된 워커에 상관없이 실행할 수 있도록 클러스터에 노드 플랫폼용 아카이브를 적재하는 순서를 넣었다.

SQL 출력·노드·Pod·StatefulSet·Helm 목록·Fluss 서버 로그와 배치표를 호스트에 남겼다. UID 확인 후 장 전용 `cleanup.sh`로 네임스페이스 삭제를 확인했다. 전용 kind 클러스터의 노드 4개를 제거한 후 해당 클러스터 라벨의 컨테이너 조회 결과는 0개였다.

이 실행은 단일 VM 안의 워커 배치와 정상 시점의 복제 상태를 검증했다. 워커 중단 시 리더 선출·쓰기 지속성, 다중 물리 호스트·영역, WSL 2 실행은 별도 검증 대상이다.

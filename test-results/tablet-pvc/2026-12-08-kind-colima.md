# TabletServer Pod 교체와 PVC 재사용

2026-12-08 KST · macOS/Colima 단일 노드 실행 · 저자 검토 대기

## 실행 조건

| 항목 | 실제 환경 |
|---|---|
| 호스트와 런타임 | macOS 27.0.1 arm64, Colima 0.10.3의 Docker Engine 28.4.0 linux/arm64 |
| 자원 | Colima 4 CPU·8GiB, 엔진 표시 메모리 8309272576바이트 |
| Kubernetes와 Helm | kind 0.33.0, 노드 및 kubectl v1.36.4, Helm 3.18.6 |
| 실행 범위 | 전용 클러스터 `fluss-pvc-20261208114425`, 독립 kubeconfig, 네임스페이스 `fluss-pvc`, 릴리스 `fluss` |
| 서버와 SQL | 공식 차트·서버 1.0.0, ZooKeeper 3.9.2, Flink 2.3.0 Java 17, Fluss 1.0.0 커넥터 |
| 저장소 | kind StorageClass `standard`, `rancher.io/local-path`, `WaitForFirstConsumer`, 회수 정책 `Delete` |
| 실습 값 | TabletServer 1개, 복제 계수 1, TabletServer PVC 1Gi, RWO. 별도 RustFS·원격 객체 저장소 미배포 |

1장의 [SQL 실행 이미지와 매니페스트](../../examples/first-deployment/README.md)를 재사용했다. [작은 환경 값](../../examples/helm/values-small.yaml)과 [PVC 설정](../../examples/tablet-pvc/values-pvc.yaml)을 순서대로 공식 차트에 전달한 뒤 `tablet.storage.storageClass=standard`를 지정했다. 렌더링 결과 StatefulSet의 claim template 이름은 `data`, 마운트는 `/tmp/fluss/data`였다. 명령과 파일은 [장별 실행 안내](../../examples/tablet-pvc/README.md)에 있다.

## 작동 증거

[쓰기 SQL](../../examples/first-deployment/sql/01-write.sql)을 빈 환경에서 한 번 실행했다. `[INFO] Complete execution of the SQL update statement.`를 확인한 뒤 [유한 읽기 SQL](../../examples/first-deployment/sql/02-read.sql)을 교체 전후 별도의 세션에서 실행했다.

| 관찰 | 교체 전 | 교체 후 |
|---|---|---|
| Pod 이름 | `tablet-server-0` | `tablet-server-0` |
| Pod UID | `289f600e-abba-4cde-a15c-363ad0836d03` | `68e2b502-0d1e-470a-be86-03836f4872f5` |
| Kubernetes 노드 | `fluss-pvc-20261208114425-control-plane` | 동일 |
| PVC 이름 | `data-tablet-server-0` | 동일 |
| PVC UID | `dc4c5fb8-fe06-46bb-b584-9b7095da0e03` | 동일 |
| PVC 상태와 용량 | `Bound`, 1Gi | 동일 |
| PV 이름 | `pvc-dc4c5fb8-fe06-46bb-b584-9b7095da0e03` | 동일 |
| PV UID | `88bf8afe-5279-4eda-9aac-ec58ef16c8b7` | 동일 |
| PV의 claimRef.uid | `dc4c5fb8-fe06-46bb-b584-9b7095da0e03` | 동일 |
| 마운트 | `/tmp/fluss/data` | 동일 |
| 마운트 기준 로그 경로 | `./ops/probe_events-0/log-0/00000000000000000000.log` | 동일 |
| SQL 읽기 결과 | `1 \| first-write`, 한 행 | `1 \| first-write`, 한 행 |

실제 작업 순서는 아래와 같다. 첫 명령이 성공한 뒤 StatefulSet이 같은 이름의 Pod를 생성하기를 기다렸다. 새 Pod의 Ready를 확인하고 관찰 전용 도구와 파일 조회, SQL 조회를 다시 실행했다. Pod 교체 전후에 쓰기를 추가하지 않았다.

```bash
k delete pod tablet-server-0 --timeout=120s
k wait --for=create pod/tablet-server-0 --timeout=120s
k wait --for=condition=Ready pod/tablet-server-0 --timeout=180s
```

교체 후 서버 로그에서 로컬 경로와 버킷을 읽는 다음 메시지를 확인했다. 시간과 로거 이름을 생략한 발췌다.

```output
Loading logs from dir /tmp/fluss/data
Loading writer state for bucket TableBucket{tableId=0, bucket=0} till offset 1
```

두 SQL 세션의 결과 표를 대조했다. 첫 번은 `1 row in set (4.06 seconds)`, 두 번째는 `1 row in set (4.26 seconds)`였다. 다음은 두 번째 세션의 출력이다.

```output
+----------+-------------+
| event_id |        note |
+----------+-------------+
|        1 | first-write |
+----------+-------------+
1 row in set (4.26 seconds)
```

## 정리와 해석 범위

쓰기·읽기 출력, 교체 전후 스토리지·경로 목록, TabletServer와 CoordinatorServer 로그를 호스트에 저장했다. 정리 도구를 잘못된 네임스페이스 UID로 호출하면 종료 코드 1로 거부했다. 일치하는 기록으로 `fluss-pvc`를 삭제하고 `kubectl wait --for=delete pv/… --timeout=180s`의 성공을 확인했다. 같은 기록으로 정리를 다시 실행해도 정상 종료했고 Kubernetes 노드는 남아 있었다. 마지막에 별도 명령으로 검증 전용 kind 클러스터를 정리한 뒤 해당 라벨의 노드 컨테이너가 0개임을 확인했다.

정상 삭제와 StatefulSet 재생성, 동일 노드와 동일 볼륨에서 한 행이 유지된 조건이다. 다른 워커로의 재배치, 물리 디스크 소실, 복제 리더 전환, 스냅샷 백업, WSL 2와 외부 CSI 스토리지는 시험하지 않았다.

# ZooKeeper·Fluss 배포와 첫 SQL 쓰기·읽기

2026-12-08 KST · 에이전트 실행 · 환경별 저자 검토 대기

## 환경과 재현 경로

| 항목 | 실제 값 |
|---|---|
| 호스트·엔진 | macOS 27.0.1 arm64, Colima 0.10.3의 기존 Docker 프로필, Engine 28.4.0 linux/arm64 |
| VM 자원 | CPU 4개, 할당 메모리 8GiB, Docker가 보고한 메모리 8309272576바이트 |
| Kubernetes | kind 0.33.0, kubectl·Kubernetes v1.36.4, control-plane 한 개 |
| 컨텍스트·네임스페이스 | 임시 kubeconfig의 `kind-fluss-first-20261208111439-01` · `fluss-first` |
| Fluss | 서버 1.0.0, 공식 Helm 차트 1.0.0, Helm v3.18.6 |
| ZooKeeper | `zookeeper:3.9.2`, 임시 저장소. 단일 Deployment의 TCP readiness 확인 |
| SQL | Flink 2.3.0, Java 17 이미지, Fluss 1.0.0용 flink-2.3 커넥터, 병렬도 1의 local batch 실행 |

실행 파일과 단계는 [첫 배포 예제](../../examples/first-deployment/README.md)에 있다. 전용 kind는 [작은 구성](../../examples/kind/small.yaml)으로 준비했다. 공식 차트 패키지의 SHA-256은 `5a4564881913819a341150fe014cd9aaa9996c42e00a50bd7b5d32f7a440b7ce`다. SQL 이미지는 새 Dockerfile과 원본 베이스 이미지·커넥터 체크섬으로 빌드했다. 이 실행의 로컬 이미지 digest는 `sha256:bce016fbb095db0eb2d641a3fba6623fc49686ff85af00fb955c1d4222562ae7`이다.

## 배포 결과

1. 전용 컨텍스트에 네임스페이스를 생성하고 UID를 보존했다. ZooKeeper Deployment와 Service를 생성한 후 rollout 성공을 확인했다.
2. 공식 배포 저장소에서 받은 차트 패키지를 지정해 새 릴리스를 `helm upgrade --install`로 설치했다. `values-small.yaml`, 대기 제한 4분을 사용했다. `helm status`의 실제 결과는 `STATUS: deployed`, `REVISION: 1`이었다.
3. 서버 Pod는 하나씩 준비됐다. `coordinator-server-hs`와 `tablet-server-hs`의 ClusterIP는 `None`, 포트는 9123과 9124였다. ZooKeeper Service는 2181 포트를 노출했다.

```output
NAME                                  READY   AGE
statefulset.apps/coordinator-server   1/1     2m18s
statefulset.apps/tablet-server        1/1     2m18s
```

TabletServer 로그에 `Registered tablet server 0 at path /tabletservers/ids/0`가 기록됐다. 같은 Pod에서 리더 슬롯 0개인 초기 상태의 readiness 검사도 성공했다. 그 시점에는 독자 테이블 생성 전이므로 실제 데이터 기록 여부는 SQL로 따로 확인했다.

## 쓰기·읽기

직접 빌드한 SQL 이미지를 kind 노드에 적재하고 `flink-client` Pod에서 실행했다. 같은 네임스페이스의 `coordinator-server-hs:9124`에 접속했다. 각 파일은 별도 SQL 세션으로, 아래와 같이 호스트 파일을 표준 입력으로 전달했다.

```bash
kubectl --context "$ctx" -n fluss-first exec -i flink-client -- \
  timeout --kill-after=5s 180s /opt/flink/bin/sql-client.sh -f /dev/stdin \
  < examples/first-deployment/sql/01-write.sql
kubectl --context "$ctx" -n fluss-first exec -i flink-client -- \
  timeout --kill-after=5s 180s /opt/flink/bin/sql-client.sh -f /dev/stdin \
  < examples/first-deployment/sql/02-read.sql
```

동기 INSERT의 실제 메시지는 `[INFO] Complete execution of the SQL update statement.`였다. 두 번째 세션에서 관찰한 출력은 아래와 같다. 소요 시간은 이 환경의 한 번의 관찰값이다.

```output
+----------+-------------+
| event_id |        note |
+----------+-------------+
|        1 | first-write |
+----------+-------------+
1 row in set (4.21 seconds)
```

두 명령 모두 종료 코드 0으로 끝났다. 쓰기와 읽기 SQL 파일은 그대로 보존했다. 관찰한 행은 빈 실습 네임스페이스에서 단 한 번 실행한 입력과 대응한다.

## 이미지를 준비할 때 관찰한 문제

로컬 Docker에 캐시된 공개 이미지를 모두 `kind load docker-image`로 옮기려던 첫 시도에서 containerd가 `content digest ... not found`로 일부 플랫폼 콘텐츠를 가져오지 못했다. ZooKeeper와 Fluss는 매니페스트의 공개 레지스트리에서 노드가 직접 pull해 배포했고, 방금 빌드한 SQL 이미지만 kind에 적재했다. 외부 Kubernetes에 사용할 레지스트리 경로로 로컬 매니페스트의 이미지 값을 교체하는 명령도 확인했다.

## 정리와 재실행

정리 도구를 잘못된 UID로 호출했을 때 종료 코드 1로 거부했고 SQL Pod가 남아 있었다. 실제 UID로 호출하자 전용 네임스페이스가 삭제됐다. 같은 기록으로 다시 호출해도 성공했다. 노드가 Ready이고 호스트의 SQL 결과가 보존됐음을 확인했다.

동일 클러스터의 빈 네임스페이스에서 예제 안내의 `helm install --repo … --version 1.0.0` 명령도 실행했다. 새 릴리스는 `STATUS: deployed`, `REVISION: 1`이었다. SQL Pod 준비 중 첫 매니페스트에 대입 대상과 동일한 이미지가 지정돼 있을 때 `kubectl set image --local`의 출력이 비어 적용에 실패했다. 매니페스트에 치환 전용 이미지 참조를 명시했고, 같은 명령으로 생성된 실제 매니페스트와 Pod 준비를 확인했다.

재실행에서도 INSERT 완료 후 별도 세션이 `1 | first-write` 한 행을 반환했다. 이때 출력은 `1 row in set (3.93 seconds)`였다. 두 번째 실습 네임스페이스를 정리한 뒤 기존 노드가 남았음을 확인하고, 검증에 사용한 전용 kind 클러스터를 따로 삭제했다. 전용 노드 컨테이너는 0개였고 실행 결과와 로그는 호스트에 보존됐다.

## 검증 범위

이 실행에서는 기존 Kubernetes 컨텍스트에서 사용할 리소스를 로컬 단일 노드에 배포했다. WSL 2, 외부 클러스터의 이미지 push·pull 권한, Node 장애, PVC 보존, RustFS를 사용한 원격 읽기는 별도 검증 항목이다.

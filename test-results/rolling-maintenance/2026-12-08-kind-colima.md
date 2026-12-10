# 9장 TabletServer 2 → 1 → 0 순차 교체

2026-12-08 KST에 macOS의 Colima VM에서 전용 kind 클러스터를 생성해 실행했다. 이 문서는 퇴거 직후에 관찰기를 시작한 최초 실행 기록이다. 교정한 본문의 표와 시각은 [퇴거 전부터 관찰한 재실행](2026-12-08-kind-quality.md)에서 확인할 수 있다. 원고 · [실행 절차와 정리](../../examples/rolling-maintenance/README.md)

## 환경과 범위

| 항목 | 실행값 |
|---|---|
| 클러스터 | `fluss-roll-130905`, 전용 kubeconfig, 컨트롤 플레인 1대·워커 3대, `fluss-roll` 네임스페이스 |
| 호스트 | macOS 27.0.1 arm64, Colima 0.10.3, Docker Engine 28.4.0, 4 CPU·8GiB(엔진 보고 8,309,272,576바이트) |
| 배포 도구 | kind 0.33.0, Kubernetes·kubectl 1.36.4, Helm 3.18.6 |
| 이미지 | kind 노드 이미지 `sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed`, Fluss 차트·서버 1.0.0, ZooKeeper 3.9.2 |
| SQL | 1장의 Flink 2.3.0/Fluss 1.0.0 커넥터 이미지. 세션별 로컬 배치 실행, 병렬도 1, 동기 쓰기 |
| 배치 | 동일 버전 TabletServer 3, 필수 hostname anti-affinity, 각 1Gi RWO PVC(`standard`); CoordinatorServer·ZooKeeper 각 1, 교체 대상에서 제외 |
| 운영 조건 | PDB `minAvailable=2`, 매 단계 교체 직전 허용 중단 1. 서버 최소 ISR 2, 테이블 복제 계수 3, 쓰기 `acks=all` |

세 워커에 Fluss·ZooKeeper와 SQL 이미지를 linux/arm64 archive로 적재했다. 릴리스는 설치 당시의 리비전 1을 유지했다. kube-Pod의 실제 이미지 식별자, 버전, 서버 설정과 배포 전후 상태는 [배포 출력](2026-12-08-kind-colima/deployment.txt)에 기록했다.

## 퇴거와 새 UID 확인

초기 SQL이 테이블 ID 0인 `ops.roll_events`를 만들었다. 버킷 0의 복제본 할당은 [0,1,2], 버킷 1은 [2,0,1], 버킷 2는 [1,2,0]이었다. 각 시점에 세 ID가 모두 ISR에 포함되고 모든 리더가 ISR 구성원이었다. 이 표의 UTC는 표본 수집을 마친 시각이다. 각 단계에서 관찰한 새 Pod의 Ready 시각과 클러스터 건강 RPC의 시각은 따로 기록했다.

| 단계 | 수집 종료 UTC | 버킷 0, 1, 2 리더 ID | 대상 Pod의 이전 → 새 UID 앞 8자 | 버킷별 ISR 수 |
|---|---|---|---|---|
| [기준](2026-12-08-kind-colima/before.json) | 04:11:55 | 0, 2, 1 | — | 3, 3, 3 |
| 서버 2 [직전](2026-12-08-kind-colima/pre-2.json) · [복귀](2026-12-08-kind-colima/after-2.json) | 04:12:34 | 0, 0, 1 | 2e6d0570 → 10e75169 | 3, 3, 3 |
| 서버 1 [직전](2026-12-08-kind-colima/pre-1.json) · [복귀](2026-12-08-kind-colima/after-1.json) | 04:13:26 | 0, 0, 2 | af3fbccc → 5923c768 | 3, 3, 3 |
| 서버 0 [직전](2026-12-08-kind-colima/pre-0.json) · [복귀](2026-12-08-kind-colima/after-0.json) | 04:14:19 | 1, 2, 2 | e09ccf5c → 4ee9a708 | 3, 3, 3 |

서버 0·1·2는 각각 `-worker3`·`-worker2`·`-worker`에 배치됐다. 각 서버의 PVC UID 앞 8자는 `f78d7608`·`2ab16306`·`e2ac36c3`였고, PV 이름은 해당 PVC UID에 `pvc-`를 붙인 값이었다. 같은 ID·Pod 이름·워커·PVC UID·PV 이름이 전후 표본에 남고 대상 Pod UID만 바뀌었다. 세 eviction 응답은 모두 성공(code 201)이었다. [퇴거 응답과 관찰 출력](2026-12-08-kind-colima/health-and-pods.txt)

## 교체 중에 관찰한 클러스터 건강 상태

각 eviction 직후 대상 외의 TabletServer를 통해 건강 RPC를 12회 호출했다. 해당 요청 시작 UTC, 원 응답의 상태와 카운터, 새 Pod의 Ready 확인 출력을 보관했다. 아래에서 GREEN(0)은 동기화 9/9·활성 리더 3/3이고, YELLOW(1)는 동기화 6/9·활성 리더 3/3이었다. 각 호출이 끝난 후 1초 간격을 뒀다. 호출 사이의 리더 선출 시간이나 요청 실패 유무는 이 자료로 알 수 없다.

| 대상 | 첫 YELLOW 요청 UTC | 첫 GREEN 요청 UTC | 관찰한 YELLOW / GREEN 횟수 |
|---|---|---|---|
| 2 | 04:12:05 | 04:12:16 | 3 / 9 |
| 1 | 04:12:58 | 04:13:05 | 2 / 10 |
| 0 | 04:13:51 | 04:14:01 | 3 / 9 |

새 UID의 Pod가 Ready가 된 후에는 별개의 건강 RPC로 GREEN을 확인했다. 매 회 복귀 시점에 세 복제본 집합을 확인한 뒤 다음 쓰기로 진행했다. 이 클러스터의 테이블은 실습 테이블 하나였다.

## 새 SQL 세션에서 읽은 행

각 단계에서 해당 ID 하나만 INSERT했다. 하나의 SQL Client가 쓰기 성공을 반환하고 종료한 뒤 새 프로세스에서 ID로 정렬한 행을 읽었다. 각 ID의 `note`는 `step-<ID>`였고 누락·중복 행은 없었다. SQL 원본 출력에는 색 제어 문자와 줄 끝 공백만 정리했다. [테이블 생성 출력](2026-12-08-kind-colima/create.txt)

| 시점 | INSERT 성공 ID | 새 세션이 읽은 ID |
|---|---|---|
| 첫 교체 전 | [900](2026-12-08-kind-colima/write-900.txt) | [900](2026-12-08-kind-colima/read-900.txt) |
| 서버 2 복귀 후 | [901](2026-12-08-kind-colima/write-901.txt) | [900, 901](2026-12-08-kind-colima/read-901.txt) |
| 서버 1 복귀 후 | [902](2026-12-08-kind-colima/write-902.txt) | [900, 901, 902](2026-12-08-kind-colima/read-902.txt) |
| 서버 0 복귀 후 | [903](2026-12-08-kind-colima/write-903.txt) | [900, 901, 902, 903](2026-12-08-kind-colima/read-903.txt) |

검증기의 `check.py after-<ID>.json <ID> --previous pre-<ID>.json`와 `verify-read.py read-<ID>.txt <ID>`는 보존된 표본으로 다시 실행할 수 있다. 교체 중에 별도의 연속 SQL 트래픽을 보내지는 않았다. 각 교체가 완료된 시점의 성공은 운영 부하의 무중단이나 응답시간 보장을 뜻하지 않는다.

## 정리 및 참고

시작할 때 기록한 UID에 해당하는 네임스페이스를 정리한 뒤 PV 세 개와 이 실습의 kind 컨트롤 플레인·워커 컨테이너 네 개가 삭제된 것을 확인했다. [정리 출력](2026-12-08-kind-colima/cleanup.txt)

실행 중 예제 단계 실패는 없었다. 관찰 도구의 중간 호출에서 YELLOW가 반환되면 공식 클래스가 종료 코드 1을 내는 것이 정상이다. 건강 출력 묶음에는 반복되는 SLF4J 로거 알림을 생략했다. 버전 간 업그레이드, WSL 2, 물리 호스트·볼륨 손실, CoordinatorServer나 ZooKeeper 교체는 이번 실행 범위 밖이다. 구체적인 복구 조건과 기본값은 [Fluss 1.0.0 유지보수 절차](https://github.com/apache/fluss/blob/v1.0.0/website/docs/maintenance/operations/upgrading.md), [건강 응답 판정 구현](https://github.com/apache/fluss/blob/v1.0.0/fluss-server/src/main/java/org/apache/fluss/server/tools/ClusterHealthReadinessCheck.java), [설정 정의](https://github.com/apache/fluss/blob/v1.0.0/fluss-common/src/main/java/org/apache/fluss/config/ConfigOptions.java)를 참고했다.

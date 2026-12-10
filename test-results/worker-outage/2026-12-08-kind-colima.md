# 버킷 리더 워커 중단과 복귀

2026-12-08 · macOS Colima의 전용 kind · 저자 검토 대기

## 구성과 관찰 방법

kind 컨트롤 플레인 한 대와 워커 세 대에 공식 Fluss Helm 차트 1.0.0·서버 1.0.0과 ZooKeeper 3.9.2를 배포했다. 워커에는 hostname별 필수 anti-affinity를 적용한 TabletServer 세 대와 1Gi PVC 세 개를 뒀다. 컨트롤 플레인에는 ZooKeeper·CoordinatorServer·SQL Client를 고정했다. 모든 SQL은 SQL Client Pod 안에서 로컬 Flink 2.3.0, 동기 DML, 배치, 병렬도 1로 실행했다.

버킷 0의 상태는 ZooKeeper의 테이블 메타데이터와 `tabletservers/tables/<table_id>/buckets/0/leader_isr`에서 읽었다. 각 표본은 호스트가 Node Ready를 읽은 뒤 ZooKeeper를 읽기까지의 구간을 기록한다. 다음 조회는 이전 표본이 끝나고 2초 후에 시작한다. SQL은 별도 클라이언트로 확인하고 명령 전후 시각을 호스트에서 기록했다. 시계는 UTC, 상대 시각의 기준은 호스트 Docker CLI에서 stop이 반환된 시각이다. [실습 명령과 복구](../../examples/worker-outage/README.md)

테이블 입력의 `client.writer.acks=all`과 서버의 `log.replica.min-in-sync-replicas-number=2`는 각각 테이블 정의와 클러스터 설정 조회로 확인한다. 기준 버전의 제품 기본값은 각각 all과 1이다. [Flink 테이블 옵션](https://github.com/apache/fluss/blob/v1.0.0/website/docs/engine-flink/options.md) · [Fluss 설정 정의](https://github.com/apache/fluss/blob/v1.0.0/fluss-common/src/main/java/org/apache/fluss/config/ConfigOptions.java)

실측에서 테이블 ID 0, 버킷 0의 할당·ISR은 [1, 2, 0]이었다. 리더 ID 1이 등록한 Pod는 tablet-server-1, 워커는 fluss-outage-131021-worker3였다. 호스트 검증기가 실습용 kind 이름·Docker worker 역할과 컨테이너 ID를 확인한 후 이 컨테이너에만 stop과 start를 전달했다. Kubernetes DNS의 두 Pod도 컨트롤 플레인에 있었다. [대상과 전체 배치](2026-12-08-kind-colima/target.json) · [변경 전 Pod·PVC](2026-12-08-kind-colima/objects-before.txt) · [DNS 위치](2026-12-08-kind-colima/dns-before.txt) · [테이블 정의와 서버 설정 응답](2026-12-08-kind-colima/create.txt)

## 실행 시각과 구간

macOS 27.0.1 arm64, Colima 0.10.3, Docker Engine 28.4.0(aarch64, 4 CPU, 8309272576바이트), kind 0.33.0·Kubernetes 1.36.4·Helm 3.18.6 환경이다. 전용 노드는 같은 Linux VM 안의 Docker 컨테이너였다. [환경 버전](2026-12-08-kind-colima/versions.txt) · [Helm 릴리스](2026-12-08-kind-colima/helm.txt)

| UTC | stop 반환 후 | 관찰 또는 응답 |
|---|---:|---|
| 04:18:59.711 | −0.296초 | 기준 Node Ready=True, 리더 1, ISR [1,2,0] |
| 04:18:59.780 | −0.227초 | 대상 컨테이너에 stop 요청 |
| 04:19:00.007 | 0 | stop 반환, 1002 시도 기록 |
| 04:19:10.240 | 10.233초 | 1002 시간 초과. 클라이언트 종료 코드 124 |
| 04:19:36.833 | 36.826초 | Node Ready=True, 새 리더 2, ISR [2,0] 첫 표본 |
| 04:19:52.443 | 52.436초 | 첫 SELECT가 40초 제한으로 종료. 호스트에서 42.20초 경과 |
| 04:19:56.578 | 56.571초 | Node Ready=Unknown 첫 표본, 리더 2, ISR [2,0] |
| 04:20:03.105 | 63.098초 | ID 1003 동기 INSERT 완료 |
| 04:20:13.895 | 73.888초 | 별도 SELECT가 1001·1003 각 1회 반환. 워커 start 요청 |
| 04:20:14.108 | 74.101초 | 같은 컨테이너 ID에 대한 start 반환 |
| 04:20:19.088 | 79.081초 | 복귀 후 Node Ready=True, 리더 2, ISR [2,0] |
| 04:20:30.130 | 90.123초 | Node Ready=True, 리더 2, ISR [2,0,1] 첫 표본 |
| 04:20:38.490 | 98.483초 | ID 1004 쓰기에서 SQL 오류. 클라이언트 종료 코드 0 |
| 04:21:19.988 | 139.981초 | 복구 단계 재개 후 조회에서 1001·1003 각 1회 |
| 04:21:30.169 | 150.162초 | 독립 점검 ID 1006 동기 INSERT 완료 |
| 04:21:40.107 | 160.100초 | 최종 새 세션에서 1001·1003·1006 각 1회 |

각 버킷·노드 표본은 순차 조회다. 시각은 표본의 종료 시각을 사용했다. SQL 완료 시각은 호스트가 프로세스 종료와 결과를 확인한 시각이다. ID 1003의 쓰기와 두 행을 반환한 읽기는 모두 워커 복귀 요청 전에 확인했다. 리더 선출의 정확한 순간, 모든 요청의 복구 시간, 데이터 손실 확률을 측정하지 않았다. [전체 표본](2026-12-08-kind-colima/timeline.jsonl) · [요청 원장](2026-12-08-kind-colima/requests.jsonl) · [중단 중 첫 읽기](2026-12-08-kind-colima/read-down.txt) · [중단 중 두 번째 읽기](2026-12-08-kind-colima/read-down-retry.txt)

## 미확정 쓰기와 복구 결과

[1002의 출력](2026-12-08-kind-colima/write-1002.txt)은 INSERT를 표시한 뒤 8초의 실습 제한으로 프로세스를 종료했다. `The OperationManager is closed`가 나타났고 클라이언트가 완료 응답을 받지 못했다. 호스트에서 본 종료까지는 10.23초였다. 이 기록만으로 해당 쓰기의 서버 도착과 저장 여부를 단정하지 않았다.

[1004의 출력](2026-12-08-kind-colima/write-1004.txt)에는 로컬 Flink MiniCluster가 실행 상태가 아니라는 `IllegalStateException`이 있었다. 프로세스 종료 코드 0에도 SQL 본문에 오류가 있어 드라이버는 성공 판정을 거부했다. 재개 경로에서 전체 ISR을 다시 확인하고, [먼저 수행한 새 조회](2026-12-08-kind-colima/read-restored-check.txt)에서 1004가 보이지 않는 것을 확인했다. 1004를 다시 쓰지 않고 [새 ID 1006의 쓰기](2026-12-08-kind-colima/write-1006.txt)를 수행했다. 이 단일 로그로 MiniCluster 오류의 근본 원인을 규명하지 않았다.

| 시도 ID | 클라이언트 응답 | 최종 행 수 |
|---|---|---:|
| 1001 | 동기 쓰기 완료 | 1 |
| 1002 | 시간 초과, 완료 미확정 | 0 |
| 1003 | 동기 쓰기 완료 | 1 |
| 1004 | SQL 실행 오류, 완료 미확정 | 0 |
| 1006 | 동기 쓰기 완료 | 1 |

[마지막 조회](2026-12-08-kind-colima/read-final.txt)에서 승인된 ID 세 건의 메모와 횟수가 일치했다. 요청 장부에 없는 ID 및 중복 행도 없었다. 1002·1004의 부재는 이 조회 시점의 결과다. [판정 출력](2026-12-08-kind-colima/check.txt)

## 실행 중 수정과 정리

첫 배포 시도에서 여러 Kubernetes 문서를 dry-run한 JSON 출력을 하나의 JSON 목록으로 해석해 실패했다. 아직 Fluss 서버와 테이블은 생성되지 않은 상태였다. UID를 확인하고 해당 네임스페이스를 지운 후 배포 절차를 기존 ZooKeeper 리소스 적용과 Deployment의 Pod 배치 패치로 바꿨다. 새 네임스페이스에서 위 절차를 실행했다.

실제 1004 오류에 사용한 재개 경로에 더해, 확인된 1004 쓰기 뒤 최종 조회만 실패한 경우와 1006을 이미 시도한 경우를 저장된 출력 사본으로 검사했다. 두 경우 모두 기존 쓰기를 반복하지 않고 다음 이름의 읽기(`read-final-2`)를 수행하도록 분기했고, 검증기가 마지막 성공한 읽기를 선택하는 것을 대조했다. 이 추가 분기 검사는 kind에 새 장애를 주입하지 않고 수행했다.

중단 전후에 같은 세 PVC가 같은 PV로 Bound였다. 이 시나리오는 기존 워커를 같은 Docker 컨테이너 ID로 복귀시켰다. [복구 후 Pod·PVC](2026-12-08-kind-colima/objects-after.txt) 종료 전에 Pod 로그를 보존했고, UID가 일치한 네임스페이스 삭제, 사용한 PV 세 개 회수, 전용 kind 노드 네 개 삭제와 남은 레이블 일치 컨테이너 0개를 확인했다. [정리 출력](2026-12-08-kind-colima/cleanup.txt)

Windows/WSL 2, 물리 호스트나 로컬 디스크의 영구 손실, 여러 워커 동시 중단, 실제 서비스 부하에서의 지연은 이번 실행 범위 밖이다.

## 품질 검토 후 kind 재실행

새 디렉터리에서 10.1절이 연결한 준비 블록으로 전용 클러스터와 이미지를 만들고, 본문으로 돌아와 차트 배포·테이블 생성·기준 쓰기를 각각 한 번 실행했다. 워커 중단과 복귀를 한 차례 수행했다. [검증 환경](2026-12-08-quality-kind/versions.txt) · [리더와 워커](2026-12-08-quality-kind/target.json)

워커 중단 반환은 2026-12-08T06:12:03.579+00:00였다. 중단 중 성공한 조회는 2026-12-08T06:13:10.225+00:00에 시작해 2026-12-08T06:13:23.476+00:00에 끝났다. 워커를 다시 시작하기 전에 그 조회가 돌려준 행은 1001 (before), 1003 (down)였다. 검증기는 조회 시작 이전의 쓰기 시도·완료 응답과 ID·내용·행 수를 대조했다. 복귀 후 최종 조회의 ID는 1001, 1003, 1004였고, 세 복제본이 ISR에 포함된 표본을 얻었다. [요청 장부](2026-12-08-quality-kind/requests.jsonl) · [중단 중 SQL](2026-12-08-quality-kind/read-down-retry.txt) · [리더·ISR 및 Ready 표본](2026-12-08-quality-kind/timeline.jsonl) · [원자료 판정](2026-12-08-quality-kind/check.txt)

실제 SQL 원본은 보존하고 중단 중 성공한 출력의 사본에서만 1001 누락, 메모 변경, 중복, 예상 밖 ID, 조회 시작 뒤에야 시도한 ID를 각각 넣었다. 총 행 수도 각 사본에 맞춰 바꿨다. 다섯 번 모두 종료 코드 1이었다. 입출력 행 수만 같은 경우에도 내용 불일치를 검출했다. [사본별 검사 결과](2026-12-08-quality-kind/negative-check.txt)

첫 클러스터 생성은 다른 단일 노드 실습 두 개가 실행되던 VM에서 systemd의 Multi-User 준비 로그를 확인하지 못해 중단됐다. 이 시도에는 Fluss가 설치되지 않았고 kind가 생성한 노드 네 개를 정리했다. VM 커널 설정을 바꾸지 않고 새 클러스터에서 다시 진행했다. 최종 정리 후 해당 전용 클러스터 레이블의 노드는 0개였다. [첫 생성 오류](2026-12-08-quality-kind/create-attempt-1.txt) · [최종 정리](2026-12-08-quality-kind/cleanup-result.txt)

# 하나의 버킷에서 원격·로컬 읽기를 분리한 결과

2026-12-08 KST · macOS/Colima에서 에이전트 실행 · 저자 기술 검토 대기

## 조건과 대조 방법

전용 단일 노드 kind `fluss-diag-133823`의 `fluss-remote` 네임스페이스(독립 kubeconfig)에서 실행했다. macOS 27.0.1 arm64, Colima 0.10.3, Docker Engine 28.4.0, VM 4 CPU·8GiB, kind 0.33.0, Kubernetes/kubectl 1.36.4, Helm 3.18.6. 공식 차트와 Fluss 서버 1.0.0, RustFS 1.0.0-beta.12, rc v0.1.36, ZooKeeper 3.9.2, Flink 2.3.0의 로컬 SQL Client와 Fluss 1.0.0 커넥터·S3 플러그인을 사용했다. [실행 버전·이미지 ID](2026-12-08-kind-colima/versions.txt) · [독자 실행 절차](../../examples/remote-diagnosis/README.md)

3장의 동일한 설정·데이터를 이번 클러스터에 새로 배포하고, 동기 INSERT 네 번을 실행했다. TabletServer는 단일 프로세스와 임시 로컬 볼륨, RustFS는 단일 Pod와 1Gi RWO PVC였다. `ops.probe_archive`의 테이블 ID는 0, 버킷은 0이었다. 객체 목록에는 시작 offset 0·10·20이 있었고 로컬에는 시작 offset 30만 남았다. 기준 SQL은 40개의 (offset, ID, 커밋 시각)을 반환했다. offset 30의 커밋 시각 `2026-12-08 04:39:57.853` UTC를 과거 쿼리의 배타적 끝점과 최근 쿼리의 시작점에 같이 넣었다. 이후 추가 입력은 없었다. [세그먼트 목록](2026-12-08-kind-colima/storage.txt) · [기준 SQL 출력](2026-12-08-kind-colima/before-baseline/sql.txt) · [경계와 행](2026-12-08-kind-colima/boundary.json)

## SQL 결과

각 시각은 호스트에서 새 reader Pod의 SQL 실행을 요청하고 결과를 수집한 UTC 구간이다. Pod 준비·삭제 시간은 제외한다. 각 단계 링크에는 반환한 모든 offset·ID, SQL 프로세스의 종료 코드와 Pod UID가 있다. 서로 다른 reader는 다운로드 경로를 공유하지 않았다.

| 단계 | 구간 | SQL 시작~종료 UTC | 상태 | 관찰값 |
|---|---|---|---|---|
| 정상 | [과거](2026-12-08-kind-colima/before-history/result.json) | 04:40:20~04:40:32 | exit 0 | offset·ID 0~29, 30행 |
| 정상 | [최근](2026-12-08-kind-colima/before-recent/result.json) | 04:40:35~04:40:46 | exit 0 | offset·ID 30~39, 10행 |
| 중단 | [과거](2026-12-08-kind-colima/incident-history/result.json) | 04:42:15~04:42:24 | exit 143 | 다운로드 실패, 반환 행 0 |
| 중단 | [최근](2026-12-08-kind-colima/incident-recent/result.json) | 04:42:28~04:42:38 | exit 0 | offset·ID 30~39, 10행 |
| 복구 | [과거](2026-12-08-kind-colima/after-history/result.json) | 04:42:43~04:42:54 | exit 0 | offset·ID 0~29, 30행 |
| 복구 | [최근](2026-12-08-kind-colima/after-recent/result.json) | 04:42:58~04:43:08 | exit 0 | offset·ID 30~39, 10행 |

중단 중 과거 reader가 기록한 예외에서 `TableBucket{tableId=0, bucket=0}`의 시작 offset 0 파일 다운로드 실패, 동일한 객체 경로의 `getFileStatus`, `rustfs-data:9000` 연결 거부를 함께 확인했다. 증거를 확보한 뒤 도구가 전용 Pod의 Java 프로세스에 TERM을 보냈다. 종료 코드 143은 그 종료 조치의 결과다. SQL 시간 제한 초과를 원격 장애의 증거로 사용하지 않았다. [같은 예외에서 뽑은 세그먼트와 연결 오류](2026-12-08-kind-colima/incident-history/download-error.txt) · [과거 reader의 SQL 종료 출력](2026-12-08-kind-colima/incident-history/sql.txt)

같은 장애가 유지된 채 최근 reader는 30~39를 모두 읽었다. RustFS Pod는 재시작 0회, 1/1 Ready였다. 관리·STS용 Service의 준비 주소는 10.244.0.8이고 그 경로의 `rc ls lab`가 버킷을 반환했다. 데이터용 Service의 준비 주소는 없었다. 복원 시 두 Service에 같은 주소가 있었고 30행·10행이 각각 기준 표본과 일치했다. [중단 상태](2026-12-08-kind-colima/route-incident.txt) · [복구 상태](2026-12-08-kind-colima/route-restored.txt)

정상 기준 1회와 구간별 6회를 서로 다른 Pod UID에서 확인했다. 저장된 결과만으로도 행을 비교할 수 있다.

```bash
python3 examples/remote-diagnosis/verify.py \
  test-results/remote-diagnosis/2026-12-08-kind-colima
```

## 최초 관찰 시도와 보완

최초 장애 시도에서 reader 안의 `tail -cq 4194304`가 `q`를 바이트 수로 해석해 로그 수집에 실패했다. 원래 Flink 로그에서는 실제 원격 다운로드 오류가 확인됐다. 수집 실패를 통과로 처리하지 않고 Service를 복구한 다음, 옵션을 `tail -q -c 4194304`로 고쳐 데이터 경로 중단부터 두 구간을 새 reader로 다시 실행했다. 위 표의 중단·복구는 수정 후의 연속 실행이다. 준비된 세그먼트와 장애 전 표본은 그대로 사용했다.

## 해석 범위와 정리

선택한 한 테이블·버킷에서 이미 원격에 복사한 구간이 S3 접근을 필요로 하고 최신 로컬 구간은 이 장애에서 계속 읽혔다. 쓰기 지속성, 업로드 적체, 자격 증명 만료, 물리 디스크 소실이나 WSL 2는 측정하지 않았다. 재시도 횟수를 줄인 전용 reader에서 관찰했으므로 운영 타임아웃이나 처리량을 추정할 수 없다. TabletServer·RustFS 전체 로그는 호스트에 보존했고 공유 파일은 SQL·경로 진단에 필요한 내용만 담았다. [태그 v1.0.0의 범위 읽기 정의](https://github.com/apache/fluss/blob/v1.0.0/website/docs/engine-flink/reads.md#stop-reading-position)

기록한 UID로 실습 네임스페이스를 삭제하고 생성한 RustFS PV의 회수 및 전용 kind 노드 삭제를 확인했다. [정리 출력](2026-12-08-kind-colima/cleanup.txt)

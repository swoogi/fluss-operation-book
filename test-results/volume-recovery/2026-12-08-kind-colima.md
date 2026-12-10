# TabletServer 한 대의 PVC 유실 후 새 볼륨 복구

2026-12-08 · macOS Colima 전용 kind · 저자 검토 대기

## 실험 조건과 판정

컨트롤 플레인 하나와 워커 세 개에 Fluss 공식 Helm 차트 1.0.0과 같은 버전의 서버, ZooKeeper 3.9.2, Flink SQL Client 2.3.0과 Fluss 1.0.0 커넥터를 배포했다. 각 워커에는 TabletServer 한 대와 기본 StorageClass의 1Gi RWO PVC 하나를 뒀다. 버킷 0에 복제 계수 3을 지정했고, 쓰기 클라이언트의 `acks=all`과 서버의 최소 ISR 2를 사용했다. 독립 SQL 세션에서 동기 INSERT와 유한 배치 SELECT를 실행했다. [재현 절차](../../examples/volume-recovery/README.md)

확인 대상은 전용 네임스페이스 `fluss-volume`의 `ops.volume_events`다. Kubernetes와 ZooKeeper를 순서대로 조회한 표본의 시작·끝을 UTC로 기록했다. 전용 StatefulSet의 마지막 순번을 분리하고 그 Pod가 마운트했던 PVC만 삭제했다. 새 PVC를 할당하기 전에 기존 PV의 삭제를 확인했다. 전체 워커나 물리 디스크를 잃게 하는 실험은 수행하지 않았다.

실행 환경은 macOS 27.0.1 arm64, Colima 0.10.3(4 CPU·메모리 8GiB 할당), Docker Engine 28.4.0, kind 0.33.0, Kubernetes 1.36.4, Helm 3.18.6, Java 17이었다. [도구·클라이언트 버전](2026-12-08-kind-colima/versions.txt) · [Fluss 이미지 식별자](2026-12-08-kind-colima/server-image.txt) · [차트 리비전](2026-12-08-kind-colima/helm-history.txt) · [서버 설정 실측](2026-12-08-kind-colima/min-isr.txt) · [테이블 생성](2026-12-08-kind-colima/create.txt)

## 한 개의 볼륨만 교체됐는가

| 상태 표본(수집 종료 UTC) | 테이블·버킷 | 등록된 서버 ID | 리더 | ISR | 대상 PVC UID 앞 8자리 |
|---|---|---|---:|---|---|
| [04:46:58.964 변경 전](2026-12-08-kind-colima/before.json) | 0·0 | 0, 1, 2 | 2 | 2, 1, 0 | 5df4878c |
| [04:47:06.974 Pod 분리](2026-12-08-kind-colima/down.json) | 0·0 | 0, 1 | 1 | 1, 0 | 5df4878c |
| [04:47:35.557 PVC·PV 회수 후](2026-12-08-kind-colima/lost.json) | 0·0 | 0, 1 | 1 | 1, 0 | 없음 |
| [04:48:02.742 복구 확인](2026-12-08-kind-colima/after.json) | 0·0 | 0, 1, 2 | 1 | 1, 0, 2 | 486bc95f |

네 표본에서 버킷 0의 할당은 [2, 1, 0]이었다. 서버 2가 빠진 동안에도 할당에는 2가 남고 등록 목록과 ISR에서 2가 빠졌다. 복귀 후 Pod UID는 `b7645842…`에서 `2dc6bd1d…`로 바뀌었다. Pod 이름 `tablet-server-2`, 노드 `fluss-volume-133844-worker`, PVC 이름 `data-tablet-server-2`는 동일했다. 대상 PV UID는 `69b35027…`에서 `63883e58…`로 바뀌었다. 서버 0·1의 PVC UID와 PV UID는 처음과 마지막 표본에서 같았다. 최초 PV 이름을 기준으로 삭제를 확인한 뒤에만 다시 서버 수를 늘렸다. [축소](2026-12-08-kind-colima/detach.txt) · [기존 볼륨 회수 확인](2026-12-08-kind-colima/reclaim.txt) · [3대로 복귀](2026-12-08-kind-colima/restore.txt)

## 살아 있는 복제본에서 무엇을 가져왔는가

최초 1201을 쓴 뒤 서버 2에서 읽은 `volume_events-0/log-0/00000000000000000000.log`는 368바이트였다. 서버 2가 빠진 동안 1202를 추가했다. 다시 쓰기 전에 서버 0·1에서 같은 경로의 파일에 sha256sum을 실행했다. [분리 전 파일 크기](2026-12-08-kind-colima/files-before.txt) · [생존 두 서버의 SHA-256](2026-12-08-kind-colima/segments-down.txt)

새 Pod의 init 컨테이너가 마운트에서 일반 파일을 찾았을 때 0개였다. 새 TabletServer는 04:47:43.845 UTC에 ID 2로 등록됐고, 04:47:43.985 UTC에 버킷 0용 fetcher를 리더 1에 추가했다. 서버 로그가 반환한 초기 offset은 0이었다. 서버 2는 복귀 후 팔로워였다. 수동 리더 전환이나 리밸런싱 요청은 실행하지 않았다. [빈 파일시스템 검사](2026-12-08-kind-colima/new-volume.txt) · [등록과 복제 시작 로그](2026-12-08-kind-colima/recovery-log.txt)

1203을 쓰기 직전 서버 2의 동일 세그먼트는 736바이트였다. 생존 두 서버에서 기록했던 해시와 복구 후 세 서버의 해시가 모두 `9f98f6efc8796b3595ad00bca6d221a7a80dfae9edf596ffd7e39b00e98f1b85`로 일치했다. 파일 측정 동안 입력을 중단했고 세그먼트는 한 개였다. SQL이 반환한 행과 별도로 복제본의 이 파일이 같은 바이트를 갖는지 확인한 결과다. [복구 후 파일 크기](2026-12-08-kind-colima/files-after.txt) · [세 서버의 SHA-256](2026-12-08-kind-colima/segments-after.txt)

## 클라이언트와 정리

| 시점 | 쓰기 성공 응답 | 새 SQL 세션의 조회 ID |
|---|---|---|
| 분리 전 | [1201](2026-12-08-kind-colima/write-1201.txt) | [1201](2026-12-08-kind-colima/read-1201.txt) |
| 나머지 두 복제본으로 운영 | [1202](2026-12-08-kind-colima/write-1202.txt) | [1201, 1202](2026-12-08-kind-colima/read-1202.txt) |
| 복제본 세 개 회복 후 | [1203](2026-12-08-kind-colima/write-1203.txt) | [1201, 1202, 1203](2026-12-08-kind-colima/read-1203.txt) |

`note`는 각 행에서 `step-<ID>`와 일치했다. 저장된 SQL의 완료 응답·조회 행과 메타데이터, 로컬 세그먼트 해시를 다시 검사했다. [판정 출력](2026-12-08-kind-colima/check.txt)

복귀 대기 중 스케줄링 전 Pod에는 아직 nodeName이 없어 첫 상태 조회 한 번이 끝나지 못했다. 상태 대기 도구가 다음 관찰을 수행해 제한 시간 내에 복구 조건을 확인했다. 쓰기나 PVC 삭제를 재시도한 경우는 없었다. SQL 출력의 ANSI 색상 코드와 줄 끝 공백은 제거했다. 서버 로그는 등록과 복귀 판정에 해당하는 행을 발췌했다.

시작할 때 기록한 UID를 확인하고 네임스페이스를 삭제했다. 새 볼륨을 포함해 마지막에 남은 PV 3개가 회수됐고 전용 kind의 컨트롤 플레인·워커 3개를 삭제한 뒤 노드 컨테이너가 남지 않았음을 확인했다. 이 실행은 macOS·Colima, 한 버킷의 작은 Log Table, 같은 워커에 동적으로 할당된 빈 볼륨으로 한정한다. WSL 2, 물리 장애 도메인, 장기 또는 대량 복제, 원격 세그먼트·PK 스냅샷, 백업 복원, 복수 볼륨 손실, 다른 CSI 드라이버 동작은 별도 검증 대상이다. [정리 출력](2026-12-08-kind-colima/cleanup.txt)

## 품질 검토 후 kind 재실행

전용 kind에서 새 테이블을 생성했다. 서버 2 분리·PVC 유실·새 볼륨 복구를 순서대로 한 번 실행했다. 분리 구간의 ISR은 [1, 0], 복구 후 ISR은 [1, 0, 2]였다. 서버 2의 PVC UID는 1e101f06에서 336e5bda, PV UID는 5e96675f에서 5f6f649f로 바뀌었다. 새 볼륨의 초기 일반 파일은 0개였다. 생존 복제본과 새 서버의 로그 해시가 일치했고 1201·1202·1203을 각각 한 번 조회했다. [검증 환경](2026-12-08-quality-kind/versions.txt) · [분리 전](2026-12-08-quality-kind/before.json) · [분리 중](2026-12-08-quality-kind/down.json) · [복구 후](2026-12-08-quality-kind/after.json) · [해시·행 대조](2026-12-08-quality-kind/check.txt)

정상 복구 후 세 Pod에 대해 노드 존 레이블·PVC·PV의 nodeAffinity·StorageClass를 조회했다. 이어 Pod 로그를 보존하고 기록된 UID의 네임스페이스를 정리했다. [Pod별 볼륨 배치](2026-12-08-quality-kind/topology.txt) · [정상 복귀 뒤 정리](2026-12-08-quality-kind/cleanup-normal.txt)

같은 전용 kind에 새 UID로 다시 배포해 마지막 TabletServer를 축소했다. Pod 2가 사라진 직후 손실 주입이나 복구 없이 로그를 수집했다. 앞선 세 Pod의 로그를 보존하고 Pod 2의 NotFound를 개별 오류 파일에 남겼다. 독립 명령으로 이 배포의 네임스페이스를 정리했고, 마지막에 전용 kind 노드가 0개임을 확인했다. [분리 직후 Pod](2026-12-08-quality-kind/interrupted/detached-pods.txt) · [수집한 로그와 길이](2026-12-08-quality-kind/interrupted/collected-logs.txt) · [로그 수집 오류](2026-12-08-quality-kind/interrupted/tablet-server-2.err) · [분리 중 정리](2026-12-08-quality-kind/interrupted/cleanup-interrupted.txt) · [노드 회수](2026-12-08-quality-kind/interrupted/cleanup-result.txt)

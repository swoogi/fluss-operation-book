# 워커별 용량과 배후 파일시스템 확장

2026-12-08 · macOS/Colima의 독립 kind · 저자 검토 대기

## 실행 조건

kind 컨트롤 플레인 한 대와 워커 세 대, 공식 Fluss Helm 차트·이미지 1.0.0, ZooKeeper 3.9.2, Flink 2.3.0과 호환 커넥터, 동기 배치 SQL, 병렬도 1이다. 네임스페이스는 `fluss-capacity`이고 Fluss 테이블은 `ops.capacity_events`다. 데이터는 세 워커의 `standard` local-path PVC에 둔다. 각 PVC는 16Mi RWO이며 워커마다 전용 배후 ext4 한 개를 설정했다. Docker 엔진을 제공하는 VM에 CPU 4개·메모리 8GiB를 할당했다. [실습 명령](../../examples/capacity-pressure/README.md) · 원고

워커마다 기존 kind 클러스터와 겹치지 않는 새 파일을 생성하고 48·64·80MiB로 정했다. 최초 포맷은 이 일반 파일만 대상으로 한다. 전용 노드가 소유한 파일, 실제 loop 장치와 마운트를 확인하고 local-path 상위에 연결했다. Pod에서 본 `df -Pk /tmp/fluss/data` 장치와 초기화 시 해당 노드에 기록한 장치가 일치해야 다음 단계로 진행했다. `df`의 1KiB 블록 열을 1024배해 정수 바이트로 보존했다. `.log` 길이는 Fluss 테이블 ID와 버킷 0이 맞는 경로에서만 합산했다.

## 버킷 배치와 실제 공간

클러스터는 fluss-capacity-134403, 테이블 ID 0, 버킷 0이었다. 네 표본에서 할당 [1, 0], 리더 1, ISR [1, 0]이 유지됐다. 세 Pod는 서로 다른 워커에 있었고 각 Pod가 본 장치는 워커 초기화 시 기록한 장치와 같았다. 아래 워커 이름은 공통 접두사 fluss-capacity-134403-를 생략했다. `available_bytes`는 데이터 디렉터리를 포함하는 파일시스템에서 사용할 수 있는 바이트다.

| 서버 ID | 워커 / 장치 | [기준](2026-12-08-kind-colima/baseline.json) | [배치 1](2026-12-08-kind-colima/batch-1.json) | [배치 2](2026-12-08-kind-colima/batch-2.json) | [확장 후](2026-12-08-kind-colima/grown.json) |
|---:|---|---:|---:|---:|---:|
| 0 | worker2 / loop1 | 55,984,128 | 51,565,568 | 47,163,392 | 78,348,288 |
| 1 | worker3 / loop2 | 71,109,632 | 66,690,048 | 62,287,872 | 62,287,872 |
| 2 | worker / loop0 | 40,863,744 | 40,863,744 | 40,862,720 | 40,862,720 |

동일한 버킷을 맡은 서버 0·1에서 해당 `.log` 파일들의 길이 합은 0 → 4,409,416 → 8,811,576 → 8,811,576바이트였다. 할당받지 않은 서버 2에는 이 버킷의 로그 파일이 없었다. 요청한 16Mi PVC 용량과 노드·Pod에서 보이는 파일시스템 크기가 다르다. 해당 마운트에는 시험 테이블 이외 파일과 파일시스템 메타데이터도 있을 수 있다. 서버 2에서의 1KiB 감소를 이 테이블의 복제본 쓰기라고 판정하지 않았다. [PVC와 Pod 위치](2026-12-08-kind-colima/objects-before.txt) · [loop 파일시스템 초기 상태](2026-12-08-kind-colima/init.txt)

서버 0의 배후 파일 크기를 64MiB에서 96MiB로 높였다. `resize2fs`가 ext4 크기를 98,304개의 1KiB 블록까지 늘렸다. 데이터 경로에서 `df`가 보고한 전체 크기는 57,381,888 → 88,566,784바이트, 가용 공간은 47,163,392 → 78,348,288바이트였다. 가용 공간의 실제 증가는 31,184,896바이트(29.74MiB)다. 나머지 두 노드의 전체 크기와 가용 바이트는 조치 전후에 동일했다. 모든 표본에서 Pod UID·PV·버킷 할당이 유지됐고 세 Node의 DiskPressure는 False였다. [파일시스템 확장 출력](2026-12-08-kind-colima/grow.txt) · [조치 후 Pod·PVC](2026-12-08-kind-colima/objects-after.txt)

## 데이터 보존

매 배치 16,384행, 같은 크기의 512자 16진 문자열을 사용했다. 각 INSERT가 동기 완료됐고 각 UTC 시각은 JSON에서 확인할 수 있다. 쓰기가 없는 세션에서 기대하는 payload를 ID로 다시 계산해 전체 집계했다. 총 행 수와 고유 ID 수가 모두 32,768이고 최소 1, 최대 32,768, payload 불일치는 0이었다. 같은 결과를 파일시스템 확장 직전과 직후 새 SQL Client에서 각각 얻었다. [첫 INSERT](2026-12-08-kind-colima/write-batch-1.txt) · [두 번째 INSERT](2026-12-08-kind-colima/write-batch-2.txt) · [확장 전 SQL](2026-12-08-kind-colima/read-before.txt) · [확장 후 SQL](2026-12-08-kind-colima/read-after.txt) · [검증기 출력](2026-12-08-kind-colima/check.txt)

```bash
python3 examples/capacity-pressure/check.py \
  test-results/capacity-pressure/2026-12-08-kind-colima
```

## 실행 범위와 정리

macOS 27.0.1 arm64, Colima 0.10.3, Docker 28.4.0, kind 0.33.0, Kubernetes·kubectl 1.36.4, Helm 3.18.6으로 실행했다. 노드 이미지는 kindest/node:v1.36.4(인덱스 sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed)다. SQL 출력의 ANSI 색상·줄 끝 공백만 제거했다. [실제 버전·이미지](2026-12-08-kind-colima/versions.txt) · [릴리스](2026-12-08-kind-colima/helm.txt)

이 실습은 두 배치가 소비한 여유와 워커 한 곳의 배후 ext4 온라인 증설, 새 SQL 세션에서의 내용 보존을 다뤘다. 디스크를 가득 채우거나 CSI 볼륨 자체를 확장하지 않았다. 같은 VM의 루프백 장치이므로 물리 디스크 성능, 운영 경보 임계값, 백업·복구 시간, 장기 입력률과 WSL 2의 재현은 별도 검증 대상이다. 입력과 확장 단계에서 오류는 발생하지 않았다. local-path 프로비저너가 적용하는 PVC 용량의 범위와 CSI 기반 확장 요건은 [local-path 문서](https://github.com/rancher/local-path-provisioner#cons)와 [Kubernetes 영구 볼륨 문서](https://v1-36.docs.kubernetes.io/docs/concepts/storage/persistent-volumes/#expanding-persistent-volumes-claims)에 따른다.

종료 시 기록한 UID로 전용 네임스페이스를 삭제했다. API에서 남은 PV가 없음을 확인한 뒤 각 mount와 backing 파일이 일치하는 loop0·1·2를 해제했다. 전용 kind 노드 네 개를 삭제했고 같은 클러스터 레이블의 컨테이너가 남지 않았다. [정리 전 PV 목록](2026-12-08-kind-colima/pvs.txt) · [정리 출력](2026-12-08-kind-colima/cleanup.txt)

## 품질 검토 후 kind 재실행

새 전용 클러스터와 이미지 적재만 준비 블록에서 실행한 뒤 13.1절로 돌아왔다. 파일시스템 접근 조건을 초기화와 해제 시점에 대조했다. 검사 중 해당 VM의 커널 설정은 변경하지 않았다. [검증 환경](2026-12-08-quality-kind/versions.txt)

| PV 조회 조건 | init 결과 | release 결과 |
|---|---|---|
| 성공, 0개 | 워커 세 대의 파일시스템을 한 번씩 초기화 | 네임스페이스의 PV 회수 후 세 마운트 해제 |
| 성공, 1개 이상 | 임시 정적 PV 한 개를 확인한 뒤 종료 코드 1, 초기화한 워커 0개 | 실제 Fluss PVC에 연결된 PV가 남아 종료 코드 1, 세 마운트 유지 |
| API Forbidden | 종료 코드 1, UID 파일 미생성·초기화한 워커 0개 | 종료 코드 1, 세 마운트 유지 |

조회 오류는 전용 kubeconfig를 유지하고 PV 목록 조회 한 호출에서만 kubectl의 사용자 가장 옵션으로 권한 없는 이름을 전달해 재현했다. kube-apiserver가 실제 Forbidden을 반환했다. 초기화 차단을 확인하고 임시 PV를 삭제했다. [빈 목록](2026-12-08-quality-kind/guard-init-empty.txt) · [초기화·PV 존재](2026-12-08-quality-kind/guard-init-existing_pv.txt) · [초기화·조회 거부](2026-12-08-quality-kind/guard-init-forbidden.txt) · [해제·PV 존재](2026-12-08-quality-kind/guard-release-existing_pv.txt) · [해제·조회 거부](2026-12-08-quality-kind/guard-release-forbidden.txt)

두 차례 입력 후 복제본을 가진 워커 중 가용 바이트가 가장 적은 fluss-capacity-152529-worker2를 선택했다. 확장 전 47,163,392바이트에서 확장 후 78,348,288바이트가 됐다. 확장 직전과 직후 서로 다른 두 SQL 세션이 고유 ID 32,768개·payload 불일치 0을 반환했다. 해제 조건을 통과한 뒤 전용 kind를 삭제하고 해당 레이블의 노드가 0개임을 확인했다. [확장 전](2026-12-08-quality-kind/batch-2.json) · [확장 후](2026-12-08-quality-kind/grown.json) · [ID와 워커별 판정](2026-12-08-quality-kind/check.txt) · [마운트 해제](2026-12-08-quality-kind/cleanup.txt) · [노드 회수](2026-12-08-quality-kind/cleanup-result.txt)

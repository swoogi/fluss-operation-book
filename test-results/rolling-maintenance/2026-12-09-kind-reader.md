# 9장 원고 순서에 따른 TabletServer 교체 검증

2026년 12월 9일(KST), macOS Colima의 arm64 Docker 엔진에 전용 kind 클러스터를 새로 만들었다. 제어면 하나와 서로 다른 워커 세 대가 Ready인 것을 확인하고 Fluss 1.0.0 차트를 설치했다. 1Gi RWO PVC 세 개, 복제 계수 3, 버킷 세 개, 최소 ISR 2, 클라이언트 쓰기 확인 방식 `all`을 사용했다. [도구 버전·리소스·Pod 이미지](2026-12-09-kind-reader/environment.txt)

## 원고를 따라 실행한 순서

1. 9.2절의 Bash 블록으로 전용 네임스페이스를 배포하고 테이블을 만들었다. ID 900을 쓴 뒤 새 세션에서 한 행을 읽었다. 초기 표본에서 세 Pod가 서로 다른 워커에 있고 세 버킷 모두 ISR이 3개였다. [초기 상태](2026-12-09-kind-reader/before.json) · [첫 조회](2026-12-09-kind-reader/read-900.txt)
2. 같은 절에서 설명한 PDB 거부 사례도 재현했다. `minAvailable`을 3으로 올려 허용 중단 수가 0이 될 때까지 기다렸다. 이때 교체 스크립트의 사전 검사가 중단됐고, 직후 표본에서 세 Pod의 UID가 모두 유지됐다. `minAvailable`을 2로 되돌려 허용 중단 수가 1인 것을 확인했다. [거부 직전](2026-12-09-kind-reader/rejected-pre.json) · [거부 메시지](2026-12-09-kind-reader/rejected.txt) · [거부 직후](2026-12-09-kind-reader/after-rejected.json) · [복원한 PDB](2026-12-09-kind-reader/pdb-restored.json)
3. 9.3절에서 `target=2`를 한 번 지정하고 **교체 전 표본과 퇴거 요청**부터 9.4절의 SQL 검사까지 실행했다. 이어서 본문에 따로 나온 `target=1`, `target=0`을 차례로 지정하고 같은 구간만 반복했다. Bash 블록은 원고에서 추출했다. 상태 검사와 그 단계까지의 SQL 검사가 모두 성공해야 다음 대상을 지정하도록 실행했다. [퇴거와 조회의 실행 순서](2026-12-09-kind-reader/sequence.txt)

## 교체별 관찰 결과

| 대상 | 교체 전후 Pod UID 앞 8자 | 복귀 뒤 버킷 0·1·2 리더 | 새 세션에서 각 한 번 읽은 ID | 자료 |
|---|---|---|---|---|
| 서버 2 | 90df03ac → 04c1f3ad | 1, 1, 0 | 900, 901 | [전](2026-12-09-kind-reader/pre-2.json) · [후](2026-12-09-kind-reader/after-2.json) · [쓰기](2026-12-09-kind-reader/write-901.txt) · [조회](2026-12-09-kind-reader/read-901.txt) |
| 서버 1 | 38ff49a9 → 49ccfd76 | 2, 0, 0 | 900, 901, 902 | [전](2026-12-09-kind-reader/pre-1.json) · [후](2026-12-09-kind-reader/after-1.json) · [쓰기](2026-12-09-kind-reader/write-902.txt) · [조회](2026-12-09-kind-reader/read-902.txt) |
| 서버 0 | ffe382ac → 3c948be4 | 2, 1, 2 | 900, 901, 902, 903 | [전](2026-12-09-kind-reader/pre-0.json) · [후](2026-12-09-kind-reader/after-0.json) · [쓰기](2026-12-09-kind-reader/write-903.txt) · [조회](2026-12-09-kind-reader/read-903.txt) |

각 교체에서 Eviction 응답 코드는 201이었다. 대상 Pod만 새 UID를 받았고 원래 워커·PVC UID·PV 이름이 유지됐다. 다음 서버를 지정하기 전 세 버킷의 ISR이 각각 3개이고 리더가 그 안에 있는지도 확인했다. [교체 및 SQL 검증기 출력](2026-12-09-kind-reader/checks.txt)

| 대상 | 기준 GREEN | 퇴거 요청 | 첫 YELLOW | YELLOW 후 첫 GREEN | 새 UID의 첫 Ready | 표본 |
|---|---|---|---|---|---|---|
| 서버 2 | 13:39:17 | 13:39:19 | 13:39:19 | 13:39:26 | 13:39:44 | [퇴거](2026-12-09-kind-reader/eviction-2.txt) · [건강 RPC](2026-12-09-kind-reader/during-2.txt) · [Pod](2026-12-09-kind-reader/pod-2.txt) |
| 서버 1 | 13:40:26 | 13:40:28 | 13:40:28 | 13:40:35 | 13:40:53 | [퇴거](2026-12-09-kind-reader/eviction-1.txt) · [건강 RPC](2026-12-09-kind-reader/during-1.txt) · [Pod](2026-12-09-kind-reader/pod-1.txt) |
| 서버 0 | 13:41:35 | 13:41:37 | 13:41:37 | 13:41:44 | 13:42:02 | [퇴거](2026-12-09-kind-reader/eviction-0.txt) · [건강 RPC](2026-12-09-kind-reader/during-0.txt) · [Pod](2026-12-09-kind-reader/pod-0.txt) |

시각은 UTC다. 건강 상태 표본의 시각은 RPC를 보내기 직전에 기록했다. 표의 첫 Ready는 새 UID를 가진 Pod에서 Ready=True를 처음 읽은 시각이다. 두 시계열은 서로 다른 경로로 조회했다. SQL 쓰기와 읽기는 각 서버의 복귀를 확인한 뒤 실행했으므로, 퇴거 도중의 쓰기 가용 시간은 이 실험으로 측정하지 않았다.

서버 로그를 저장한 뒤 전용 네임스페이스를 정리했다. PV가 남지 않은 것을 확인한 다음 전용 kind 클러스터를 삭제했고, 해당 클러스터 레이블을 가진 노드 컨테이너는 0개였다. [정리 결과](2026-12-09-kind-reader/cleanup.txt)

## 함께 교정한 장의 대조 범위

- **10.2절.** 기존 cold-kind 기록에 `down_samples.py`를 다시 실행했다. 중단 구간의 첫 표본은 12:02:27.164 UTC에 Ready=True였고, Ready=Unknown을 처음 읽은 표본은 12:03:19.451 UTC였다. 개정 문장은 독자의 실행에서 False나 Unknown 표본이 없을 때의 기록 방법도 제시한다. [중단 구간 표본](../worker-outage/2026-12-09-cold-kind/timeline.jsonl)
- **13.2절.** 입력 SQL의 ID 문자열 원문과 x·y·z 접두사를 대조했다. ID 16384를 예로 네 SHA-512 결과를 다시 계산하자 각각 ASCII 128자였고, 16,384행의 논리 입력량은 8,388,608바이트였다. 기존 cold-kind 결과에 검증기를 다시 실행해 볼륨 확장 전후 32,768개 ID와 payload 검사가 통과했다. [입력 SQL](../../examples/capacity-pressure/sql/batch.sql) · [확장 후 조회](../capacity-pressure/2026-12-09-cold-kind/read-after.txt)
- **부록.** Colima 프로필에서 `docker version`의 클라이언트·서버 API는 모두 1.51이었다. `docker info`의 엔진 데이터 경로는 `/var/lib/docker`였다. Mac의 `df -h .`는 저장소가 있는 호스트 파일시스템을, `colima ssh -- df -h /var/lib/docker`는 VM의 데이터 디스크를 조회했다. WSL 2는 별도 검증 범위다.

## 통합 전자책 확인

최종 전자책은 B5 97쪽이며 빈 페이지는 0쪽이다. 차례 링크 21개의 이동 위치와 표시 쪽수를 대조했다. 교정한 지면을 렌더링해 61쪽의 첫 교체 대상, 62~63쪽의 다음 대상과 SQL 검사, 63쪽의 이번 실행 표를 확인했다. 전권 표 30개의 428셀이 원고와 일치했고 한 글자만 다음 줄로 넘어간 셀은 없었다. 통합 전자책

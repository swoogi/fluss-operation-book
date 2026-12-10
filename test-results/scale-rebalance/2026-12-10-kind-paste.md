# 8.4절 · 대화형 Bash에서 재배치 요청과 완료 판정

2026-12-10, macOS arm64의 기본 Bash 3.2.57과 Colima(4 CPU, 8GiB)에서 새 kind 클러스터를 만들었다. Kubernetes 1.36.4, Helm 3.22.2, Fluss 차트·이미지 1.0.0을 사용했다. 제어면 하나와 워커 세 대가 Ready였고 kube-proxy와 CoreDNS의 rollout이 끝난 뒤 8.2절부터 실행했다. [도구 버전](2026-12-10-kind-paste/versions.txt) · [네 노드](2026-12-10-kind-paste/nodes.txt)

## 원고의 블록을 붙여 넣었을 때

1. 원고에서 Bash 블록을 추출해 같은 셸에서 이미지 빌드·적재, Helm 배포, ID 801 입력·조회, 지속 읽기·쓰기 시작, TabletServer 한 대 증설 순으로 실행했다. 호스트 이미지 빌드는 기존 캐시를 사용했다. 최초 CoordinatorServer 1/1, TabletServer 2/2와 SQL 클라이언트 Ready, PVC 두 개 Bound를 확인했다. 세 번째 서버 등록 직후 그 서버에 할당된 복제본은 0개였다. [배포 직후](2026-12-10-kind-paste/installed.txt) · [세 시점의 서버별 복제본·리더](2026-12-10-kind-paste/placement-check.txt)
2. PTY에서 `/bin/bash --noprofile --norc -i`를 열고 8.4절의 첫 Bash 블록 전체를 한 번의 `os.write`로 보냈다. 줄별 응답을 기다리거나 ID를 추가로 입력하지 않았다. 요청이 반환한 유일한 ID는 `f519e027-9d40-4268-9394-6a18cb70beee`였다. 첫 상태 조회가 같은 ID의 `COMPLETED`, `100%`를 반환했고, 블록의 종료 코드는 0이었다. `phases.tsv`에는 요청 표식 1796898781287, 완료 표식 1796898794247이 차례로 기록됐다. 같은 결과 파일에 대해 `sql wait-status` 한 줄만 다시 실행해도 같은 ID의 `COMPLETED`가 돌아왔다. [붙여 넣은 블록](2026-12-10-kind-paste/pasted-block.txt) · [요청 결과](2026-12-10-kind-paste/rebalance.txt) · [조회 결과](2026-12-10-kind-paste/status.txt) · [한 줄 재조회](2026-12-10-kind-paste/single-command-status.txt) · [시각 장부](2026-12-10-kind-paste/phases.tsv)
3. 완료 후 서버 0·1·2의 복제본은 4·5·3개였고, 여섯 버킷에서 할당과 ISR이 일치했다. 단계 확인용 SQL은 ID 801~803을 모두 반환했다. 지속 입력 209건은 모두 성공했고, 1,396회의 poll 중 오류는 0건이었다. 지속 읽기와 새 SQL 세션에서 209개 ID와 값이 각각 한 번씩 조회됐다. [최종 배치](2026-12-10-kind-paste/placement-after.json) · [단계별 SQL 결과](2026-12-10-kind-paste/read-after.txt) · [지속 요청 검증](2026-12-10-kind-paste/probe-check.txt) · [요청 장부](2026-12-10-kind-paste/probe.tsv) · [새 SQL 세션](2026-12-10-kind-paste/probe-final.txt)

요청부터 완료 확인까지 12.960초가 걸렸다. CoordinatorServer 로그에서 첫 버킷 이동 시작과 남은 작업 0건 사이의 시간은 793ms였다. 요청·확인 구간에서 시작한 쓰기는 26건, 최대 쓰기 응답은 567ms, 최대 행 수신 시간은 905ms였다. 8.5절 본표의 208건과 732ms는 12월 9일 실행에서 얻은 값이다. [이번 구간별 결과](2026-12-10-kind-paste/summary.json) · [서버 로그 발췌](2026-12-10-kind-paste/coordinator-server-0.log) · [12월 9일의 지연 측정](2026-12-09-kind-live.md)

## 완료로 기록하면 안 되는 입력

같은 실행의 컨텍스트와 네임스페이스 UID, 요청까지의 세 표식을 별도 디렉터리에 복사했다. 각 경우 `pipefail`을 켜고 원고와 같은 상태 조회 파이프라인과 `&&` 뒤의 완료 표식을 실행했다. 아래 네 경우 모두 종료 코드가 0이 아니었고, 표식 장부의 세 줄은 원본과 같았다. [오류 메시지와 남은 표식](2026-12-10-kind-paste/negative-cases.txt) · [터미널 단계별 판정](2026-12-10-kind-paste/terminal-checks.txt)

| 입력 | 관찰한 결과 |
|---|---|
| 제출 결과가 `Empty set` | ID가 한 행 필요하다는 진단으로 종료 |
| 제출 결과에 같은 ID가 두 행 | 중복도 한 행 조건에서 거부 |
| 정상 제출 파일에 다른 ID를 명시 | 제출 ID와 다르다는 진단으로 종료 |
| 실제 서버에 없는 ID 한 행 | `list_rebalance`가 요청 ID와 실제 작업 ID를 담은 오류를 반환하고 조회 실패 |

로그를 저장한 뒤 원고의 정리 명령으로 네임스페이스를 삭제했다. 전용 kind 노드 네 개를 삭제한 뒤 해당 클러스터 라벨의 컨테이너가 0개임을 확인했다. [정리 기록](2026-12-10-kind-paste/cluster-cleanup.txt)

# 이슈 #1 · 6~9장 검증

2026년 12월 10일 macOS arm64에서 실행했다. Colima 4 CPU·8GiB의 Docker 28.4.0에 제어면 하나와 워커 세 개를 새로 만들었다. kind v0.33.0, Kubernetes v1.36.4, Helm v3.22.2, Fluss와 공식 차트 1.0.0, Flink SQL Client 2.3.0을 사용했다. WSL 2는 이 실행에 포함하지 않았다. [도구 버전과 노드](issue-1-middle/versions.txt)

## 6·7장 이미지 전달과 SQL

두 장은 각각 새 Bash에서 1장 클라이언트 이미지의 별도 태그를 `client_image`에 지정한 뒤 `export CLIENT_IMAGE="${client_image:?}"`를 실행했다. 레지스트리 주소 형태의 태그 `registry.example.invalid/issue-1/flink-sql:local`을 공통 적재 도구로 kind 노드에 전달하고 설치기를 자식 셸로 실행했다. 두 경우 모두 Ready Pod의 이미지가 정확히 그 태그였다. 실제 레지스트리 전송은 시험 범위에서 제외했다. 변수가 빈 새 Bash에서는 내보내기 단계가 종료 1로 중단됐다. [6장 Pod 이미지](issue-1-middle/ch6/image.txt) · [7장 Pod 이미지](issue-1-middle/ch7/image.txt)

- 6장은 텅 빈 버킷의 끝 offset 0에서 시작했다. 여섯 건을 입력한 뒤 같은 서버에서 6으로 증가했고, 새 SQL 세션에서 ID 601~606과 여섯 note가 각각 일치했다. [판정 출력](issue-1-middle/ch6/check.txt)
- 7장은 설정 변경·프로세스 교체·롤백을 거쳐 버킷 수 1/1/3/1을 관찰했다. 설정 3과 원복 후 연 새 세션에서 모두 `original_events`의 701·702와 `changed_events`의 703을 한 번씩 읽었다. 기록의 네임스페이스 UID를 틀리게 준 시도는 Helm 변경 전에 거부됐으며, 이 시점의 이력은 리비전 1만 남았다. [판정 출력](issue-1-middle/ch7/verify.txt)

## 8장 연속 관측의 정상 종료와 만료

서버 두 대·버킷 여섯 개로 시작해 TabletServer 한 대를 추가하고 복제본을 재배치했다. 같은 작업 ID의 `COMPLETED`를 확인한 뒤 쓰기와 읽기를 정상 종료했다. 연속 입력 231건, 쓰기 오류·시간 초과 0건, poll 1,410회, poll 오류 0건이었다. 실시간 읽기와 새 SQL 세션 모두 231개 ID·값을 각각 한 번씩 반환했다. 이번 실행의 최대 쓰기 응답은 606ms, 같은 행을 읽기까지의 최대 시간은 906ms였다. [구간별 집계](issue-1-middle/ch8/summary.json) · [요청 장부](issue-1-middle/ch8/probe.tsv) · [새 SQL 조회](issue-1-middle/ch8/probe-final.txt)

같은 SQL Pod에서 정상 장부를 보존한 뒤 `timeout 1s sleep 3`의 실제 종료 코드 124를 별도 실패 시험의 관측 프로세스 종료 상태로 넣었다. 이 방법은 20분 만료 후의 판정을 재현하며 정상 231건을 다시 입력하지 않는다. `probe stop`은 부분 장부를 복사하고 종료 1, `probe verify`는 새 SQL을 호출하기 전에 종료 1, `window report`도 종료 1이었다. [저장한 종료 상태](issue-1-middle/expired/probe-exit-code) · [종료 시 출력](issue-1-middle/expired/stop.log) · [조회 판정](issue-1-middle/expired/verify.log) · [시간 구간 판정](issue-1-middle/expired/report.log)

공유 Docker VM의 가용 공간을 확보하기 위해 7장 정리 후에는 두 장의 검증용 이미지 별칭을 전용 노드에서 회수했다. 8장에서는 세 이미지가 네 노드에 모두 적재된 것을 확인한 뒤 실습 Pod가 없는 전용 제어면의 사본만 회수했다. TabletServer의 디스크 경보 설정은 유지했다. [노드별 이미지](issue-1-middle/ch8/loaded-on-nodes.txt)

## 9장 순차 교체

쓰기 900과 새 세션의 한 행을 확인했다. PDB의 허용 중단 수를 0으로 만든 시험에서는 퇴거가 거부됐고 세 Pod의 UID가 유지됐다. PDB를 복구한 뒤 원고 순서인 2→1→0으로 교체했다. 매회 대상 Pod의 UID만 바뀌었고 세 버킷의 복제본과 ISR이 맞았다. 새 세션에서 읽은 ID는 차례로 900~901, 900~902, 900~903이었다. [사전 거부](issue-1-middle/ch9/rejected.txt) · [세 차례의 판정](issue-1-middle/ch9/checks.txt) · [마지막 조회](issue-1-middle/ch9/read-903.txt)

## 8·9장 결과 표 판정

두 장의 결과 표를 끝까지 해석한 뒤 행 수를 Flink SQL Client가 보고한 완료 건수와 대조한다. 8장은 쓰기 장부와 실시간 수신 행 각각의 ID·값·횟수까지 검사한다. 9장은 해당 교체 단계까지 입력한 ID와 값을 순서대로 대조한다. 8장의 이전 정상 출력 2개와 9장의 단계별 출력 12개는 모두 통과했다. 같은 판독기로 12장의 보관 결과 12개도 읽을 수 있었다.

이번 kind 실행의 8장 최종 조회와 9장 마지막 조회 사본에 다음 네 가지 변경을 각각 적용했다. 원본은 둘 다 종료 0, 각 사본은 모두 종료 1이었다. [사례별 종료 상태와 오류 메시지](issue-1-middle/bad-sql.txt)

| 바꾼 내용 | 8장 | 9장 |
|---|---|---|
| 표의 마지막 데이터 행까지만 남김 | 종료 1 | 종료 1 |
| 완료 건수만 1 증가 | 종료 1 | 종료 1 |
| 중복 ID와 공백을 담은 잘못된 note 행을 추가하고 건수도 증가 | 종료 1 | 종료 1 |
| note 안에 열 구분자 `|`가 든 행을 추가하고 건수도 증가 | 종료 1 | 종료 1 |

## 시계 오차와 측정 경계

[12월 9일 kind 결과](scale-rebalance/2026-12-09-kind-live.md)의 복사본에서 Coordinator 로그 시각만 200ms 늦춰 같은 보고서를 다시 계산했다. 서버 이동 시간은 그대로 732ms였지만 그 구간에서 시작한 쓰기는 1건에서 2건으로, 최대 응답 시간은 343.759ms에서 435.731ms로 바뀌었다. 여러 호스트에서 시각을 비교할 때 경계 표본을 구분해야 하는 이유다. 이 수치는 저장한 시각을 바꿔 재계산한 값이다. [두 계산의 출력](issue-1-middle/clock-check.txt)

6~9장의 전용 네임스페이스와 실습 클러스터를 정리한 뒤 이 kind 이름을 가진 노드 컨테이너가 0개임을 확인했다. [클러스터 정리 기록](issue-1-middle/cleanup.txt)

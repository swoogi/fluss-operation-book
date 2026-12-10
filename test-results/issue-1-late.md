# 이슈 #1 · 10~12장 복구 및 정리 검증

2026년 12월 10일, macOS arm64에서 Colima 0.10.3(4 CPU·8GiB), Docker Engine 28.4.0, kind v0.33.0, Kubernetes·kubectl v1.36.4, Helm 3.22.2와 Python 3.14.6을 사용했다. Fluss 서버와 차트는 1.0.0, Flink SQL Client는 2.3.0이다. 정상 실행 기록과 실패 조건을 넣은 기록은 아래에서 각각 확인할 수 있다.

## 10장 · 워커 중단, 원래 셸을 잃은 뒤 복귀

전용 세 워커 kind에 설치했다. 이전 레지스트리의 `CLIENT_IMAGE`를 export한 채 시작했으며, 배포된 `flink-client` Pod의 이미지는 이번에 적재한 `fluss-ops/flink-sql:2.3.0-fluss-1.0.0`이었다. 버킷 리더의 워커가 중단된 동안 1002 쓰기는 제한 시간 안에 완료 응답을 받지 못했다. 중단 중의 읽기와 1003 쓰기는 완료됐다. 복귀 뒤 1004 쓰기와 새 세션의 조회가 성공했고 최종 행은 1001·1003·1004 각각 한 건이었다. [요청 장부](issue-1/late/ch10/requests.jsonl) · [판정](issue-1/late/ch10/check.txt)

같은 실행에서 기록으로 식별한 워커를 다시 중단해 Docker의 실행 상태가 false이고 ISR이 두 개인 것을 확인했다. 원래 `DOCKER_CONTEXT`, `DOCKER_HOST`, `KUBECONFIG`, `CLIENT_IMAGE`가 없는 새 Bash에서 기록된 엔진과 kubeconfig를 복원했다. `--restore-only`가 반환한 컨테이너 ID가 원래 대상과 같았다. Node Ready=True인 첫 표본(11:23:48 UTC)은 ISR [2, 1]이었고 마지막 표본(11:24:02 UTC)은 [2, 1, 0]이었다. [시작 전 표본](issue-1/late/ch10/fresh-shell-before.json) · [새 셸의 출력](issue-1/late/ch10/fresh-shell.txt)

## 11장 · 새 셸 복구와 실패한 reader 재시도

40행을 입력한 후 데이터용 Service를 차단했다. 과거 조회에서 관찰한 원격 객체의 다운로드가 실패했고 최근 조회는 10행을 읽었다. 복구 시험을 위해 다시 차단한 상태에서 새 Bash를 열었다. 저장된 kubeconfig로 selector를 복원하자 두 Service에 같은 준비 주소가 나타났다. [새 셸에 넘기기 전 경로](issue-1/late/ch11/route-before-new-shell.txt) · [복구 후 경로](issue-1/late/ch11/route-restored.txt)

전용 네임스페이스에 임시 ResourceQuota(`count/pods=0`)를 적용하자 `probe after history`가 reader Pod를 만들 때 API가 `Forbidden: exceeded quota`를 반환했다. 할당량을 해제하고 `probe after history --retry`로 같은 조회를 실행했다. 실패한 시도의 reader 이름과 API 오류는 별도 디렉터리에 남았고 새 reader가 기준 offset 0~29의 30행을 읽었다. 완료한 과거 조회에 다시 `--retry`를 지정하자 기존 결과를 보존하며 거부했다. 최근 조회는 offset 30~39의 10행을 읽었다. 기준 및 각 구간의 결과가 있는 reader UID는 서로 다른 7개였다. [Pod 생성 실패](issue-1/late/ch11/after-history.failed-9175724a3cd5/kubectl-errors.txt) · [재시도한 과거 조회](issue-1/late/ch11/after-history/result.json) · [전체 판정](issue-1/late/ch11/check.txt)

최초 검증 하니스에서는 할당량 사용량 조회 키를 `count.pods`로 써 빈 값이 반환됐다. API 응답의 실제 키 `count/pods`로 고친 뒤 같은 클러스터와 입력 기록에서 실패 주입부터 이어서 검증했다.

## 12장 · 한 서버의 볼륨 교체

이전 레지스트리의 `CLIENT_IMAGE`를 내보낸 셸에서 전용 kind를 생성했다. 실제 클라이언트 Pod의 이미지가 노드에 적재한 태그와 같은지 대조한 뒤 첫 입력을 보냈다. 서버 2를 분리하고 같은 버킷에 1202를 썼다. 복구 뒤 새 볼륨에 생긴 `ops/volume_events-0/log-0/00000000000000000000.log`는 736바이트였다. 생존한 두 서버에서 구한 쓰기 후 SHA-256과 복구 후 세 서버의 해시는 모두 `828f78a6…40dc7af3`이었다. 새 PVC·PV의 UID, 세 서버의 ISR 재합류, 새 SQL 세션에서 1201·1202·1203 각각 한 행을 확인했다. [분리 중 파일](issue-1/late/ch12/segments-down.txt) · [복구 후 파일](issue-1/late/ch12/segments-after.txt) · [전체 판정](issue-1/late/ch12/check.txt)

## 실패 조건

저장소 루트에서 `PYTHONDONTWRITEBYTECODE=1 python3 test-results/issue-1/late/check-failures.py`를 실행했다. 정리 실패 조건에는 실제 삭제를 대신해 호출을 기록하는 명령 대역을 사용했다. [재현 코드](issue-1/late/check-failures.py) · [종료 코드와 삭제 호출 횟수](issue-1/late/negative.txt)

| 조건 | 관찰한 결과 |
|---|---|
| 10·11·12장 각각 네임스페이스 UID 불일치, 클러스터 UID 불일치, Docker 엔진 변경, API 조회 실패 | 12개 조합 모두 네임스페이스·kind 삭제 요청 0회. 올바른 신원에서는 장마다 네임스페이스 정리 뒤 kind 삭제 1회 |
| 10장 재시작 전후의 장부 쓰기에서 디스크 공간 부족(`ENOSPC`) | 이미 확인한 컨테이너 ID로 Docker 시작 호출 1회. 기록 오류도 호출자에게 전달 |
| 12장 대상 파일 경로를 전부 다른 테이블 또는 버킷으로 바꾼 실측 사본 | 두 경우 모두 종료 코드 1. 원래 12월 9일 기록은 통과 |
| 12장 SQL 출력에 중복 ID와 공백이 든 값을 한 행 추가하고 완료 건수를 늘림. 별도 사본에서는 완료 건수 줄 삭제 | 두 경우 모두 종료 코드 1 |

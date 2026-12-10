# 11장 새 터미널 복구 검증

2026-12-10 macOS arm64의 Colima(4 CPU·8GiB)에서 전용 단일 노드 kind 클러스터를 새로 만들었다. kind v0.33.0, 노드 및 kubectl v1.36.4, Helm 3.18.6, 공식 Fluss 1.0.0 차트로 배포했다. 기존에 준비한 arm64 이미지 아카이브의 Fluss 1.0.0, ZooKeeper 3.9.2, RustFS 1.0.0-beta.12, rc v0.1.36, 원격 reader를 빈 노드에 적재했다. [실행 버전](versions.txt) · [SQL 전체 판정](check.txt)

1. 정상 상태에서 40건을 쓰고 원격에는 시작 offset 0·10·20, 로컬에는 30인 세그먼트가 남는 것을 확인했다. 경계 시각은 10:25:18.977 UTC였다. 기준·과거·최근 세 reader가 각각 40·30·10행을 반환했다. [원격·로컬 목록](storage.txt) · [기준 행과 시각](boundary.json)
2. 기존 Bash에서 11.2절의 EXIT 복구 trap을 건 상태로 데이터 Service의 연결을 끊었다. 독립 reader의 과거 조회는 offset 0 원격 객체를 받을 때 `rustfs-data:9000` 연결 거부를 기록했다. 최근 조회는 30~39의 10행을 반환했다. 관리 경로에서 버킷이 보이고 데이터 경로의 준비 주소가 없는 상태를 저장했다. 관찰을 마친 뒤 이 실습을 수행하던 셸에 SIGKILL을 보내 EXIT 복원이 실행될 수 없는 터미널 손실을 재현했다. [원래 셸](old-shell.txt) · [중단 당시 경로](route-incident.txt) · [다운로드 예외](incident-history/download-error.txt)
3. 별도 PTY에 초기화 파일을 읽지 않는 새 대화형 Bash를 열었다. 새 셸은 실습 변수·함수나 kubeconfig를 전달받지 않았다. `DOCKER_CONTEXT`도 지정하지 않은 상태에서 원고의 명령으로 저장된 컨텍스트 파일을 찾았다. 원고 첫 줄에 원래 실행 디렉터리를 넣은 후, 저장한 네임스페이스 UID와 실제 UID가 같은지 확인했다. 이때도 데이터용 준비 주소는 0개였다. [새 셸의 환경과 실행 출력](fresh-shell.log) · [새 셸에서 복원 전 조회](route-new-shell-before.txt)
4. 새 셸의 `storage-access.sh online`이 준비 주소 `10.244.0.8`을 반환했다. 관리용·데이터용 Service가 같은 주소를 가리켰고, 관리 경로에서 S3 버킷 `fluss/`가 보였다. 새 reader 두 개에서 과거 offset·ID 0~29와 최근 30~39가 기준과 같은 순서로 각각 한 차례씩 반환됐다. 전체 판정에 사용한 reader Pod UID는 7개 모두 달랐다. [복구 명령 출력](online.txt) · [복구 후 경로](route-restored.txt) · [과거 조회](after-history/sql.txt) · [최근 조회](after-recent/sql.txt)
5. 서버 로그를 보존하고 실습 네임스페이스와 이 실행의 kind 클러스터를 삭제했다. [정리 결과](cleanup.txt)

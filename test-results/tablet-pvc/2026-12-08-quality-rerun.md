# 2장 PVC 재연결과 세그먼트 목록 대조

2026-12-08 KST · macOS arm64 Colima·단일 노드 kind. 1장을 정리한 후 같은 노드의 별도 네임스페이스 fluss-pvc에 새 릴리스를 설치했다. [환경](../first-deployment/2026-12-08-quality-rerun.md)

1. standard 클래스의 1Gi PVC에 마운트한 데이터 디렉터리에 이벤트를 한 번 썼다. 새 SQL 세션에서 1·first-write 한 행을 읽고, Pod에서 find를 실행해 세그먼트 목록을 저장했다. [객체와 마운트](2026-12-08-quality-rerun/before.txt) · [파일 목록](2026-12-08-quality-rerun/before-files.txt) · [조회 행](2026-12-08-quality-rerun/before-read.txt)
2. TabletServer Pod만 삭제했다. 생성과 Ready를 기다린 뒤 같은 조회를 반복했다. Pod UID는 1854fa1d에서 516da1e8로 바뀌었다. PVC·PV UID는 각각 d6dda550·8ed1496f로 유지됐다. 파일 목록의 diff는 비었고, 새 TabletServer가 쓰기 상태를 불러온 뒤 다시 한 행을 읽었다. [객체와 마운트](2026-12-08-quality-rerun/after.txt) · [파일 목록](2026-12-08-quality-rerun/after-files.txt) · [서버 시작 로그](2026-12-08-quality-rerun/reopen.txt) · [조회 행](2026-12-08-quality-rerun/after-read.txt)
3. 실행 중에는 Pod 교체 전후에 추가 입력을 하지 않았다. 이번 비교가 확인한 범위는 같은 노드에 다시 연결한 동일 PVC와 PV, 마운트에서 관찰한 상대 파일명, SQL에서 읽은 내용이다.

전용 네임스페이스를 삭제하고 회수 정책 Delete인 PV가 사라진 것을 확인했다.

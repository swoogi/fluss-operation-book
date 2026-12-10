# 독자 실행 절차 교정 검증

2026-12-10, macOS arm64·Colima. 8장과 11장은 각각 새 kind 클러스터에서 실행했다. 아래 표는 이번에 직접 확인한 범위와 각 실행의 원자료를 연결한다.

| 교정 위치 | 검증 방법과 관찰 결과 |
|---|---|
| 8.4절·14.3절 대화형 입력 | 8장의 여러 줄을 macOS 대화형 Bash에 한 번에 전달했다. 요청이 반환한 ID의 상태가 `COMPLETED`일 때 완료 시각이 기록됐다. 빈 결과·중복 결과·불일치 ID·이력이 없는 ID에서는 완료 표식이 생기지 않았다. 14장의 조회는 컨텍스트·네임스페이스·Pod를 인수로 전달해 두 종류의 PV에서 실행했다. [8장 실행](scale-rebalance/2026-12-10-kind-paste.md) · [14장 실행](deployment-decision/2026-12-10-kind/README.md) |
| 11.3절 새 터미널 복구 | 데이터 Service의 연결을 끊은 셸을 강제 종료했다. 새 대화형 Bash에서 저장한 kubeconfig를 선택해 UID를 대조하고 selector를 복원했다. 새 reader가 과거 30행과 최근 10행을 장애 전과 같은 offset·ID로 반환했다. [실행 기록](remote-diagnosis/2026-12-10-kind-fresh-shell/README.md) |
| 5.1절·9.2절 SQL 이미지 전달 | 5장은 별도 Bash에서 세 클라이언트 매니페스트에 전달된 레지스트리 주소를 확인했다. 9장 원고와 README의 이미지 준비 명령은 이번 8장 세 워커 실행과 같은 블록이다. 5장의 실제 사설 레지스트리 pull과 9장의 롤링 교체 전체는 이번 실행에 포함하지 않았다. [명령·이미지 검사](2026-12-10-installation-corrections.md) |
| 1.3절 설치 전 DNS 점검 | ZooKeeper Pod에서 실제 DNS 검색 목록을 읽었다. 공식 차트 1.0.0을 기본 도메인과 사용자 도메인으로 렌더링해 ZooKeeper·두 Fluss 서버 주소를 확인했다. 비기본 도메인에서의 실클러스터 기동은 이번 검증 범위 밖이다. [차트 렌더링 결과](2026-12-10-installation-corrections.md) |
| 부록 Helm 선택 | Helm 3.22.2와 Kubernetes 서버 1.36.4 조합에서 8장의 CoordinatorServer 1/1, TabletServer 2/2, SQL 클라이언트 Ready와 두 데이터 PVC의 Bound를 확인했다. [도구·서버 버전](scale-rebalance/2026-12-10-kind-paste/versions.txt) · [배포 직후](scale-rebalance/2026-12-10-kind-paste/installed.txt) |
| 14.3절 클래스 없는 PV | 동일한 조회 스크립트가 클래스 없는 정적 PV에서는 LocalVolume과 노드 제약을 반환했다. 동적 PVC에서는 `rancher.io/local-path`와 `WaitForFirstConsumer`가 나왔다. [두 경로의 출력](deployment-decision/2026-12-10-kind/README.md) |

Intel WSL 2 검증은 [기존 실행 기록](2026-12-10-wsl2-example-fixes.md)을 따른다.

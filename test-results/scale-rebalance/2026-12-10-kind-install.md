# 8.2절 · 새 kind의 이미지 준비와 초기 배포

2026-12-10, macOS Colima(arm64, 4 CPU·메모리 약 8GB). 부록의 세 워커 구성으로 새 kind 클러스터를 생성하고 네 노드 Ready, kube-proxy와 CoreDNS의 rollout 성공을 확인했다. Docker 28.4.0, kind 0.33.0, Kubernetes 1.36.4, Helm 3.18.6을 사용했다. [도구 버전](2026-12-10-kind-install/versions.txt) · [노드 목록](2026-12-10-kind-install/nodes.txt)

## 실행 순서와 관찰값

1. 새 클러스터의 제어면과 워커 세 대에서 `crictl images`를 조회했다. 세 실습 이미지와 일치하는 행은 없었다. [적재 전 노드별 조회](2026-12-10-kind-install/prior-images.txt)
2. 원고 8.2절에서 Bash 블록을 추출해 같은 셸에서 순서대로 실행했다. 현재 컨텍스트를 확인한 뒤 `linux/arm64`의 SQL 이미지를 1장 Dockerfile로 빌드하고 Fluss 1.0.0과 ZooKeeper 3.9.2를 받아 하나의 아카이브로 적재했다. 호스트 Docker에는 이전 빌드 캐시가 있었으며 이번 빌드는 캐시를 사용했다. 설치 후 노드 네 대 모두에서 SQL 이미지 ID `2b32b9e80ff70`, Fluss `62c3a6e809644`, ZooKeeper `1dce8ad5062fb`를 확인했다. [노드별 이미지 목록](2026-12-10-kind-install/loaded-images.txt)
3. `deploy.sh install`이 공식 차트 1.0.0을 설치하고 SQL 클라이언트 Ready까지 기다렸다. CoordinatorServer는 1/1, TabletServer는 서로 다른 워커에서 2/2, ZooKeeper와 SQL 클라이언트는 각각 1/1이었다. `data-tablet-server-0`과 `data-tablet-server-1`은 각각 1Gi로 Bound였다. [설치 직후 조회](2026-12-10-kind-install/installed.txt)
4. 이어지는 원고의 블록으로 테이블을 만들고 ID 801 한 건을 썼다. 새 SQL 세션은 `801, before` 한 행을 반환했다. 서버 0과 1은 각각 복제본 6개와 리더 3개를 맡았다. [SQL 출력](2026-12-10-kind-install/read-before.txt) · [배치 표본](2026-12-10-kind-install/placement-before.json) · [판정](2026-12-10-kind-install/placement-check.txt)
5. 호스트에 결과를 보존한 후 전용 네임스페이스와 이번 kind 클러스터를 삭제했다. [정리 기록](2026-12-10-kind-install/cleanup.txt)

이번 재실행의 범위는 이미지 준비부터 초기 배포와 첫 행 조회까지다. 서버 증설과 재배치 중 208건의 연속 쓰기·읽기는 [12월 9일 독립 실행](2026-12-09-kind-live.md)의 결과다.

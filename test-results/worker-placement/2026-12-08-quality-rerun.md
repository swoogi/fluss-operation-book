# 서문의 세 워커 전환과 4장 배치 재실행

2026-12-08 KST · macOS arm64의 별도 Colima 프로필에서 실행했다. [엔진이 보고한 자원](2026-12-08-quality-rerun/docker.txt)을 함께 남긴다. kind 0.33.0, Kubernetes 1.36.4, Helm 3.18.6, Fluss 차트 1.0.0, Flink SQL Client 2.3.0과 Fluss 커넥터 1.0.0을 사용했다.

1. 서문의 세 워커 분기대로 새 이름과 전용 kubeconfig를 만들고 multi-worker.yaml로 kind를 생성했다. 제어면 하나와 워커 세 개의 Ready와 서로 다른 hostname을 확인했다. [노드 목록](2026-12-08-quality-rerun/nodes.txt)
2. 전용 네임스페이스에서 ZooKeeper를 준비하고 4.2절의 Helm 설치를 한 번 실행했다. 서버·SQL 이미지는 검증 호스트에 보관한 같은 태그의 arm64 아카이브에서 적재했다. CoordinatorServer 1개와 TabletServer 3개, SQL Pod가 준비됐다. [Pod 위치](2026-12-08-quality-rerun/pods.txt)
3. 빈 테이블에 이벤트 한 건을 넣고 새 세션에서 101·worker-check 한 행을 읽었다. 테이블 ID, 세 서버의 광고 주소와 Pod 위치, 세 버킷의 리더·할당·ISR을 대조하는 observe.py가 종료 코드 0을 반환했다. 각 버킷에서 서로 다른 워커 둘에 복제본이 있었고, 두 복제본 모두 ISR에 들어갔다. [조회 행](2026-12-08-quality-rerun/read.txt) · [전체 배치표](2026-12-08-quality-rerun/placement.txt)
4. UID를 대조해 전용 네임스페이스를 정리하고 서문의 도구로 새 kind를 삭제했다. 해당 클러스터 라벨의 노드 컨테이너 수가 0임을 확인했다. [정리 기록](2026-12-08-quality-rerun/cleanup.txt)

워커 네트워크와 스토리지는 한 VM 안에 있다. 이 배치표의 서로 다른 hostname은 독립된 물리 호스트나 존을 입증하지 않는다.

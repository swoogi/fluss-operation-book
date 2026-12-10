# 서문과 1장 교정 후 실행 기록

2026-12-08 KST · 저장소 기준 커밋 a70771f에 작업 중인 교정을 적용했다. 기존 macOS arm64 Colima VM에서 Helm 3.18.6·Buildx·kind 0.33.0·kubectl 1.36.4를 확인했다. Docker가 보고한 자원은 CPU 4개·메모리 8,309,272,576바이트였다. 이번 실행은 기존 설치를 사용했다. 새 Mac의 Homebrew 설치와 WSL 2는 실행 범위에서 제외했다. [버전과 자원](2026-12-08-quality-rerun/versions.txt)

1. 서문의 단일 노드 구성으로 전용 kind를 만들고 노드 Ready와 기본 StorageClass를 확인했다. [노드와 클래스](2026-12-08-quality-rerun/node-and-class.txt)
2. 저장소 루트의 새 Bash에서 1장의 변수로 Dockerfile을 빌드했다. 노드가 보고한 arm64만 Docker 아카이브에 저장해 kind에 적재했다. 서버·ZooKeeper 이미지는 같은 태그의 로컬 캐시를 사용했다. ZooKeeper가 준비된 뒤 공식 저장소의 fluss 1.0.0 차트를 한 번 설치했다. 두 StatefulSet이 1/1이 되고 두 headless Service가 생겼다. [배포 결과](2026-12-08-quality-rerun/resources.txt)
3. 설치된 ConfigMap에서 ZooKeeper 주소와 메타데이터 경로를 읽었다. 최초 조사에서 추정한 ConfigMap 이름으로 조회해 NotFound를 받았다. 네임스페이스의 ConfigMap 목록을 조회해 차트가 만든 fluss-conf-file을 찾았다. 공용 ZooKeeper 예시 값을 같은 차트에 넣어 helm template으로 [두 키의 렌더링](2026-12-08-quality-rerun/shared-zk-render.txt)을 별도로 확인했다. 외부 ZooKeeper로의 실제 연결은 이 실행의 범위 밖이다. [실제 설정](2026-12-08-quality-rerun/zookeeper.txt)
4. SQL Pod에서 두 서버의 광고 이름을 조회했다. 입력 완료 후 별도 SQL 세션에서 이벤트 1·first-write 한 행을 읽었다. [이름과 IP](2026-12-08-quality-rerun/dns.txt) · [조회 행](2026-12-08-quality-rerun/read.txt)
5. 전용 네임스페이스를 UID 기준으로 지운 뒤 같은 단일 노드에 2장을 독립 설치했다.

# 3장 원격 파일과 새 reader 교정 후 실행 기록

2026-12-08 KST · 2장 정리 후 같은 [단일 노드 kind](../first-deployment/2026-12-08-quality-rerun.md)에 새 fluss-remote 네임스페이스로 설치했다. 로컬 Dockerfile로 S3 플러그인을 포함한 Flink 2.3.0 클라이언트를 빌드하고 arm64 아카이브를 kind에 적재했다. 서버 이미지는 같은 태그의 로컬 캐시를, 차트는 공식 1.0.0 배포 파일의 로컬 사본을 사용했다. [독자 실행 절차](../../examples/rustfs/README.md)

1. RustFS 1Gi PVC가 Bound가 된 뒤 입력 SQL을 한 번 실행했다. 완료된 INSERT 네 개로 10행씩 쓴 뒤 같은 테이블·버킷에서 offset 0의 원격 파일이 있고 로컬에 없는지 살폈다. [로컬 파일과 원격 키](2026-12-08-quality-rerun/storage.txt)
2. 새 reader의 정상 조회에서 offset 0~39와 이벤트 ID 0~39가 각각 한 번씩 나왔다. 입력 식을 다시 계산해 각 ID의 전체 SHA-256을 대조했다. [정상 40행](2026-12-08-quality-rerun/healthy-rows.json)
3. 데이터용 Service의 준비 주소가 0개가 된 사이, STS용 Service에는 준비된 Pod 주소가 하나였고 관리 계정의 rc ls lab은 fluss/를 반환했다. 이 명령은 토큰 발급 시험이 아니다. 새 reader에서는 같은 다운로드 예외에 원격 세그먼트와 rustfs-data:9000 연결 실패가 남았다. [관리용 EndpointSlice](2026-12-08-quality-rerun/management-endpoints.txt) · [본문 명령의 ready 출력](2026-12-08-quality-rerun/management-ready.txt) · [관리용 버킷 목록](2026-12-08-quality-rerun/buckets.txt) · [다운로드 예외](2026-12-08-quality-rerun/download-error.txt)
4. 데이터용 Service를 원복하고 새 reader에서 같은 offset별 ID와 전체 페이로드 해시 40개를 다시 비교했다. 두 JSON 배열은 같았다. 독립된 reader UID 세 개, 경로를 끊고 다시 연결한 결과 및 SQL 판정도 함께 보존했다. [복구 40행](2026-12-08-quality-rerun/recovered-rows.json) · [단계별 판정](2026-12-08-quality-rerun/verification.txt)

서버 로그를 호스트에 수집한 뒤 실습 전용 네임스페이스를 지우고 서문의 전용 kind를 정리했다. [노드 컨테이너 종료 확인](2026-12-08-quality-rerun/cleanup-single.txt) WSL 2 검증은 별도로 진행한다.

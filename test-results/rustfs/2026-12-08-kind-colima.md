# RustFS 원격 로그 읽기와 접근 복구

2026-12-08 KST · macOS Colima의 kind에서 실행 · 저자 검토 대기

[독자 실행 절차](../../examples/rustfs/README.md) · [관찰값과 해시](2026-12-08-observations.json)

## 환경과 입력

단일 control-plane 노드를 가진 kind 0.33.0·Kubernetes 1.36.4에서 Helm 3.18.6으로 공식 Fluss 차트 1.0.0을 배포했다. macOS arm64, Colima의 Linux Docker Engine 28.4.0, CPU 4개, Docker 표시 메모리 8,309,272,576바이트를 사용했다. 이 수치는 시험 환경이다. Windows WSL 2 실행과 최소 자원 측정은 남아 있다.

Fluss 이미지 1.0.0, ZooKeeper 3.9.2, RustFS 1.0.0-beta.12와 rc v0.1.36, Flink 2.3.0/Java 17에 Fluss 1.0.0 커넥터와 S3 플러그인을 넣은 이미지로 진행했다. `standard` StorageClass가 단일 RustFS용 RWO 1Gi PVC를 바인딩했다. RustFS 디스크 검사 우회 옵션은 설정하지 않았다. 최종 배포의 관리용 `rustfs`와 데이터용 `rustfs-data` 서비스는 같은 Pod 주소 `10.244.0.21`을 가리켰다. 새 Secret의 자격 증명으로 `rc mb`가 버킷을 생성했다.

`ops.probe_archive`에 seq 0~39의 4,096바이트 payload를 10행씩 기록했다. Flink SQL의 동기 INSERT 완료 메시지 네 번을 확인했다. 유효한 데이터를 기록한 뒤 reader에서 같은 테이블을 세 차례 조회했다. reader Pod는 각각 독립된 로컬 배치 SQL 작업을 실행했다. 세 Pod가 동일한 S3A 재시도 설정과 로그 설정을 사용했다.

## 최종 관찰

| 시점 | 실제 결과 |
|---|---|
| 원격 복사와 로컬 정리 | table ID 0, 버킷 0에서 RustFS의 닫힌 로그 세그먼트 시작 offset은 0·10·20, TabletServer 로컬 파일의 시작 offset은 30 |
| 정상 reader | offset 0~39와 ID 0~39를 각 한 번씩 조회했다. 각 payload의 해시가 입력 식으로 다시 계산한 값과 일치했다. |
| 접근 중단 | `rustfs-data`의 준비된 EndpointSlice 주소가 사라졌다. `rustfs`를 사용한 `rc ls lab`에서는 `fluss/`가 조회됐다. |
| 장애 reader | 실제 reader 로그의 같은 예외에 원격 세그먼트 다운로드 실패, 해당 `s3://fluss/remote-data/...` 객체의 `getFileStatus`, `Connect to rustfs-data:9000 ... Connection refused`가 함께 기록됐다. |
| 복구 reader | Service 주소가 다시 `10.244.0.21`로 돌아왔다. 정상·복구 reader의 전체 (offset, seq, digest) 40개가 일치했다. 두 정렬 결과 파일의 SHA-256도 일치했다. |

예외를 수집한 뒤 실습 도구가 전용 reader의 SQL 프로세스를 중단했다. 해당 SQL 로그 마지막에 원격 종료 코드 137이 기록됐고 호스트 셸의 `wait`는 127을 반환했다. 장애의 판정 근거는 reader가 기록한 세그먼트와 endpoint의 연결 거부다. 이 실험에서 보존된 범위는 단일 노드의 Service 경로 변경 중의 기존 원격 객체다.

## 처음 시도한 구성과 보완

1. 최초 읽기 SQL이 `ops.probe_archive$changelog` 식별자에서 파싱 오류를 냈다. 특수 문자가 있는 테이블 부분을 백틱으로 감싼 뒤 같은 테이블에서 재실행했다.
2. Service endpoint가 없는 시점에 JSONPath 필터가 null 배열을 처리하지 못했다. EndpointSlice의 null을 빈 목록으로 처리한 뒤 전환을 확인했다.
3. 최초에는 S3와 STS가 같은 Service 주소를 사용했다. 그 Service를 차단하자 `Failed to get file access security token`, `Connect to rustfs:9000 ... Connection refused`, `No AWS Credentials`가 나타났다. 이 상태에서 다운로드 실패에는 토큰 발급의 영향도 들어간다. 엔드포인트를 S3 데이터용과 관리·STS용으로 나누고 새 네임스페이스에서 쓰기부터 재실행했다.
4. 진단 시 첫 SQL 시간 제한만으로는 원격 파일 실패를 확인할 수 없었다. SQL Client 로그의 덮어쓰기를 방지하고 각 reader에 같은 S3A 재시도 한도를 적용했다. 장애 시 Fluss downloader의 예외 한 건에서 원격 객체와 데이터 Service의 네트워크 원인을 찾는다. SQL 프로세스의 종료 코드나 준비 시간 초과는 이 판정을 대신할 수 없다.
5. 초기 object-client는 RustFS 준비 전에 alias 설정을 시도해 재시작했다. 최종 배포는 RustFS readiness 통과 뒤 alias와 버킷을 초기화했다. 최종 실행 시 서버·도구 Pod의 재시작 횟수는 모두 0이었다.

## 정리와 증적

TabletServer·CoordinatorServer·RustFS 로그와 Pod·PVC 목록을 호스트에 저장한 뒤 예제의 `cleanup.sh`를 실행했다. 기록된 UID의 네임스페이스와 이 실행의 PV `pvc-4edf7ac0-013f-4fe4-b763-5364d697b79d`가 삭제됐고, 전용 kind 클러스터 해제 뒤 해당 라벨을 가진 노드 컨테이너는 0개였다. 이 저장소에는 비교에 필요한 경로·오류·해시만 수록한다.

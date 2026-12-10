# 서문~5장 편집 교정과 실습 검증

2026-12-09 KST · 기준 커밋 `cdd94f7` 위 교정본 · macOS arm64, Colima 기본 VM 4 CPU·8GiB, Helm 3.18.6, kind 0.33.0, Kubernetes 1.36.4. Fluss 서버·차트·Flink SQL 커넥터 1.0.0, Flink 2.3.0(Java 17)을 사용했다. WSL 2는 별도 검증 대상이다.

## 1~2장 · 메타데이터와 스토리지 클래스

1장의 ZooKeeper 배포 명세는 단일 Pod에 영속 볼륨을 연결하지 않는다. 서문에 버전 조합을 모으고 1장 표와 설명에 실습에서의 메타데이터 보존 범위를 표시했다. 2장은 준비 단계에서 선택한 StorageClass를 Helm 설치에 재사용한다. [ZooKeeper 명세](../examples/first-deployment/zookeeper.yaml) · [2장 준비](../examples/tablet-pvc/README.md#시작-조건)

다른 클래스 이름을 선택한 경우를 확인했다. 정식 Helm 차트 1.0.0에 본문의 두 values 파일과 `--set-string tablet.storage.storageClass="$storage_class"`를 전달해 TabletServer StatefulSet을 렌더링했다. 준비 단계의 값 `editorial-rwo`가 `volumeClaimTemplates[].spec.storageClassName`에 그대로 나왔다. 이 이름으로 볼륨을 프로비저닝하지는 않았다. 기존 `standard` 클래스에서 Pod만 교체한 실행은 전후 PVC·PV UID와 SQL 행을 보존했다. [이전 kind 실측](tablet-pvc/2026-12-08-quality-rerun.md)

## 3장 · 입력은 한 번, 복사 상태만 반복 조회

새 단일 노드 kind `fluss-ch01-20261209182647-39456`에서 `standard`가 기본 클래스인 것을 확인했다. RustFS 1Gi RWO PVC가 Bound인 상태에서 3장용 Fluss를 설치했다. Fluss·RustFS·SQL 이미지는 호스트에 저장한 동일 태그의 arm64 아카이브를 적재했다. 입력 SQL을 한 번 호출해 4개의 동기 INSERT 완료 메시지를 얻었다. 이후의 관찰·장애·복구에서는 추가 입력이 없었다. [입력 SQL](../examples/rustfs/sql/write.sql) · [대기 도구](../examples/rustfs/wait-storage.sh)

| 단계 | 관찰한 값 |
|---|---|
| 대기 성공 | 테이블 ID 0·버킷 0. RustFS 파일의 시작 offset 0·10·20, 로컬 30. 같은 실행 디렉터리의 `storage.txt`에 목록을 보존했다. |
| 정상 조회 | offset과 ID가 각각 0~39에서 한 번씩 나왔고 ID별 SHA-256 40개가 일치했다. |
| 데이터용 Service 차단 | 준비 주소 0개. 새 reader에서 같은 예외에 원격 세그먼트 다운로드 실패와 `rustfs-data:9000` 연결 거부가 함께 기록됐다. 관리용 Service는 준비 상태였고 관리 계정으로 `fluss/`를 조회했다. |
| 원복 후 조회 | 준비 주소 `10.244.0.8` 복귀. 새 reader에서 정상 표본의 offset·ID·전체 해시와 40행 모두 일치했다. |

대기 실패도 별도로 시험했다. 격리한 Bash에서 kubectl의 응답만 대역으로 제공하고 실제 `wait-storage.sh`와 `observe-storage.sh`를 실행했다. 원격과 로컬 양쪽에 offset 0이 계속 있는 응답을 2초간 반환했다. 도구는 `storage.txt`에 마지막 목록을 남기고 종료 코드 1을 반환했다. 정상 실행과 같은 디렉터리 변수를 사용했고, 대기 코드에는 입력 SQL 호출이 없다.

단일 노드에서 네임스페이스와 전용 kind를 정리한 뒤 4장용으로 새 클러스터를 생성했다.

## 4장 · 같은 셸에서 최초 이미지 빌드부터 SQL까지

제어면 하나와 워커 세 개의 새 kind에서 전용 실행 디렉터리를 만들었다. 그 디렉터리에 클라이언트 아카이브가 없는지 확인한 뒤 [4장 README의 kind용 빌드·적재 명령과 Pod 배포 명령](../examples/worker-placement/README.md#sql-client-준비)을 실행했다. 이번 실행은 호스트의 Docker 베이스 이미지와 BuildKit 레이어 캐시를 사용했다. 서버 이미지는 별도로 적재했다.

| 단계 | 결과 |
|---|---|
| 이미지 빌드 | 첫 배포 예제 디렉터리를 빌드 컨텍스트로 넘겼다. Docker가 출력한 arm64 이미지 매니페스트는 b59e82fc로 시작했다. |
| 적재와 입력 | 워커 아키텍처 arm64를 조회하고 새 아카이브를 생성해 kind에 적재했다. 클라이언트 Pod가 Ready가 된 뒤 같은 셸에서 4장 예제의 입력 SQL을 한 번 실행했다. |
| 새 세션 읽기 | 이벤트 101, worker-check 한 행 |
| 버킷 0 | 리더 2, 할당·ISR [2, 1], 서로 다른 워커 2개 |
| 버킷 1 | 리더 1, 할당·ISR [1, 0], 서로 다른 워커 2개 |
| 버킷 2 | 리더 0, 할당·ISR [0, 2], 서로 다른 워커 2개 |

첫 배포 경로에만 Dockerfile이 있고 4장 경로에만 create-and-write.sql이 있다. 동일한 셸에서 빌드에는 first, SQL과 배치 조회에는 base를 사용해 두 경로 모두 확인했다. 다른 레지스트리에 게시하는 분기는 이번 실행 범위 밖이다.

## 5장 · 경로 검사와 권한 판정의 범위

4장의 전용 네임스페이스를 정리한 뒤 같은 kind에 새 `fluss-access`를 설치했다. 수정한 [경로 검사](../examples/client-access/observe-route.sh)와 본문의 `pipefail`·`tee` 명령을 실행했다.

| 대상 | EndpointSlice와 reader의 DNS 조회 | reader의 TCP 9124 |
|---|---|---|
| CoordinatorServer headless Service | 10.244.3.4로 일치 | open |
| TabletServer의 광고 DNS 이름 | 10.244.4.4로 일치 | open |

정상 경로에서는 파이프라인이 성공하고 완료 문구를 출력했다. 실패 대조에는 동일한 스크립트의 실행용 사본을 사용했다. reader Pod 안에서 처음 조회하는 호스트 이름만 예약 도메인 `route-test.invalid`로 바꾸고 나머지 조회와 Kubernetes 리소스를 유지했다. reader의 DNS 검사 종료 코드 2가 호스트의 `tee`를 거쳐 그대로 반환됐고 완료 문구가 출력되지 않았다. 본문 5.1절

인증·권한에 관한 12월 8일 보존 SQL 출력 9개는 기존 검증기로 따로 재판정했다. 잘못된 비밀번호는 인증 거부, READ 부여 전과 회수 후에는 읽기 거부, READ 부여 후에는 1·access-check 한 행이 나왔다. 해당 SQL 검증기의 입력에는 DNS·TCP 기록이 들어가지 않는다. 12월 9일 새 클러스터에서 직접 수행한 5장 검사는 위의 정상 경로와 DNS 실패 대조다. [보존 SQL 결과](client-access/2026-12-08-kind-colima.md)

전용 네임스페이스와 두 kind 클러스터를 정리하고 이번 실행의 클러스터 라벨에 해당하는 노드 컨테이너가 0개임을 확인했다.

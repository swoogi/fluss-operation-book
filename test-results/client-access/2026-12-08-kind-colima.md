# 클라이언트 접속·인증·테이블 권한 검증

2026-12-08 KST · macOS/Colima · 저자 검토 대기

## 실행 조건

| 항목 | 실제 값 |
|---|---|
| 호스트 | macOS 27.0.1 arm64, Colima Linux VM 4 CPU·8GiB, Docker Engine 28.4.0 |
| 클러스터 | kind 0.33.0, 노드·kubectl v1.36.4, Helm 3.18.6, `fluss-access-121035` 단일 노드 |
| 서버 | 공식 Fluss 차트·이미지 1.0.0, ZooKeeper 3.9.2, CoordinatorServer·TabletServer 각 1대 |
| 클라이언트 | Flink 2.3.0 Java 17, Fluss 1.0.0 커넥터, admin·reader·invalid 별도 Pod |
| 격리 범위 | 독립 kubeconfig, `fluss-access` 네임스페이스, 릴리스 `fluss`, 외부 공개 포트 없음 |
| 대상 | `cluster.fluss.probe_events`, 한 버킷·복제본 한 개, `(1, 'access-check')` 한 행 |

차트 패키지의 SHA-256은 `5a4564881913819a341150fe014cd9aaa9996c42e00a50bd7b5d32f7a440b7ce`다. 실제 노드가 사용한 Fluss 이미지 digest는 `sha256:ff461b45438033da4fd1c2556d3f978f3603bb3632fe075c2bd57388339a58cb`, 세 클라이언트의 Pod 상태에 기록된 동일한 이미지 digest는 `sha256:4df0804bc15ae86793c95cbe91b0c0eba9bf23811bcfc3658d8107c721e7993e`다. [배포 값](../../examples/client-access/values.yaml) · [클라이언트 SQL](../../examples/client-access/sql/connect.sql) · [재현 절차](../../examples/client-access/README.md)

## 주소와 신원

두 headless Service의 `CLUSTER-IP`는 `None`, 서비스 포트는 9123·9124였다. reader Pod에서 `coordinator-server-hs`가 `10.244.0.7`, `tablet-server-0.tablet-server-hs.fluss-access.svc.cluster.local`이 `10.244.0.6`으로 해석됐다. 각각의 EndpointSlice와 일치했고 두 TCP/9124 연결이 성공했다. TabletServer의 실제 광고 주소는 두 번째 이름의 9124번 포트였다. 공식 차트에서 읽은 설정은 `INTERNAL:SASL,CLIENT:SASL`이고, readiness 로그에는 `Cluster health GREEN`이 있었다.

같은 사용자 이름 `reader`를 쓰는 두 Pod에 서로 다른 JAAS 파일을 마운트했다. 올바른 자격 증명으로 실행한 SQL Pod의 UID는 `d0bb57e3-e775-43d3-b47f-70994ce72a10`, 의도적으로 다른 비밀번호를 제공한 Pod는 `8610110d-7fa7-456a-815d-b03015a29339`였다. 두 Pod를 포함해 전체 6개 Pod의 주 컨테이너 재시작 횟수는 0이었다. 테이블 접근 시험마다 새 Flink SQL 프로세스를 실행했다.

## SQL과 ACL 대조

| 단계 | 실제 응답 |
|---|---|
| admin 초기화 | 테이블 생성, 1행 쓰기 완료 메시지 및 DESCRIBE 추가의 `success` |
| 초기 ACL | `User:reader`, `cluster.fluss.probe_events`, `ALLOW`, `DESCRIBE`, host `*` 1개 |
| invalid 카탈로그 생성 | `AuthenticationException: Authentication failed: Invalid username or password` |
| reader DESCRIBE | `event_id BIGINT`, `note STRING` 2행 |
| reader SELECT, READ 부여 전 | `AuthorizationException: No permission to READ table probe_events in database fluss` |
| admin READ 추가 및 목록 | `success`, 같은 principal/resource/host의 DESCRIBE·READ 2개 |
| reader SELECT, 부여 후 | 반환 행 `1 / access-check`, `1 row in set` |
| admin READ 회수 및 목록 | `success`, DESCRIBE 1개 |
| reader DESCRIBE 및 SELECT, 회수 후 | 같은 2열의 메타데이터, READ 재거부 |

쓰기, 초기 ACL, 인증 실패, 스키마 조회, 읽기 거부, 부여, ACL 확인, 허용 읽기, 회수, ACL 재확인, 스키마 재조회, 최종 읽기 거부를 각각 실행했다. 12개 SQL 프로세스의 종료 코드는 모두 0이었다. 실패 시 SQL 출력에는 `[ERROR]`와 원인 예외가 있었고, 정상 읽기에만 데이터 1행이 있었다. 다음은 저장한 결과에 [검증기](../../examples/client-access/verify-results.py)를 적용한 출력이다.

```text
acl=DESCRIBE -> DESCRIBE,READ -> DESCRIBE
invalid_login=rejected schema_before_and_after=2_columns
read_before=denied read_granted=1/access-check read_revoked=denied
```

## 체크아웃에서 다시 판정하기

[SQL 출력 발췌](2026-12-08-kind-colima/)는 위 kind 실행에서 보관한 9개 SQL 결과의 행·개수·오류 부분이다. ANSI 색상, 실행한 SQL 문장과 스택 위치는 제외했다. 실습에서 만든 테이블과 principal만 들어 있다. 저장소 루트에서 아래 명령을 실행해 위 세 줄과 비교한다. 발췌본으로 검증기를 다시 실행해 같은 판정을 얻었다.

```bash
python3 examples/client-access/verify-results.py \
  test-results/client-access/2026-12-08-kind-colima
```

## 초기 실패와 해석 범위

세 이미지를 `kind load docker-image`로 함께 적재했을 때 containerd의 멀티플랫폼 import가 `content digest … not found`로 중단됐다. 노드 플랫폼인 linux/arm64로 저장한 동일한 SQL 이미지 아카이브를 `kind load image-archive`로 적재했고, 노드는 레지스트리에서 Fluss·ZooKeeper 이미지를 가져왔다. 이후 모든 Pod가 Ready에 도달했다.

클러스터 내부 DNS·TCP, SASL/PLAIN 로그인과 한 테이블의 ACL 변경 후 새 세션을 확인했다. WSL 2, 외부 클라이언트, 전송 암호화, 장기 실행 중인 읽기에서의 권한 회수는 시험하지 않았다.

SQL 출력과 서버 로그를 호스트에 보존했다. 실행 기록의 UID를 확인하는 정리 도구로 네임스페이스를 삭제하고 조회 결과가 비었음을 확인했다. 전용 kind 클러스터를 제거한 뒤 이 클러스터 라벨의 노드 컨테이너 수도 0개였다.

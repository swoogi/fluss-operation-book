# Fluss 클라이언트 접속, 인증과 테이블 권한

클러스터 내부에서 동일한 테이블의 메타데이터와 행을 읽는다. reader의 비밀번호, 서버 ACL 중 한 조건씩 변경하고 새 Flink SQL 세션의 결과를 대조한다.

## 시작과 정리 범위

Bash, Python 3, kubectl, Helm 3, Kubernetes 컨텍스트가 필요하다. [1장 이미지](../first-deployment/README.md)의 Flink SQL 클라이언트와 Fluss 1.0.0, ZooKeeper 3.9.2 이미지를 노드가 사용할 수 있게 한다.

일반 Kubernetes에서는 1장에서 레지스트리에 게시한 이미지의 전체 주소를 설치기에 전달한다. 새 Bash를 열었다면 먼저 `client_image`에 그 주소를 대입한다. 같은 셸에서 이어서 실행하면 1장에서 정한 값을 그대로 쓸 수 있다.

```bash
export CLIENT_IMAGE="${client_image:?게시한 이미지 주소를 client_image에 지정하세요}"
```

로컬 kind에서는 1장의 이미지 적재 절차로 이번 클러스터의 모든 노드에 이미지를 넣고 `export CLIENT_IMAGE=fluss-ops/flink-sql:2.3.0-fluss-1.0.0`으로 적재한 태그를 지정한다.

저장소 루트에서 같은 Bash 세션을 사용한다. 이 장의 전용 네임스페이스는 `fluss-access`다. 비어 있는 새 환경에서 시작하며 실습 종료 시 네임스페이스 안의 Secret, 데이터, Pod를 삭제한다. 준비 도구는 기존 네임스페이스가 있으면 중지한다. 실행 로그에는 비밀번호를 출력하지 않도록 SQL 밖에서 JAAS 파일을 읽는다. 원본 서버·클라이언트 로그는 개인 작업 디렉터리에 보존한다.

설치기는 ZooKeeper Pod의 DNS 검색 목록에서 읽은 `cluster_dns_domain`을 출력하고 ZooKeeper 주소와 두 서버의 광고 주소에 적용한다. 1장에서 확인한 도메인을 직접 지정할 때는 `setup.sh`의 세 번째 인수로 전달한다.

```bash
ctx=$(kubectl config current-context)
kubectl --context "$ctx" cluster-info
base=examples/client-access
mkdir -p .local
out=$(mktemp -d "$PWD/.local/access.XXXXXXXX")
bash "$base/setup.sh" "$ctx" "$out"
k() { kubectl --context "$ctx" -n fluss-access "$@"; }
```

배포 성공을 확인하고 reader Pod에서 접속 경로를 검사한다.

```bash
set -o pipefail
bash "$base/observe-route.sh" "$ctx" | tee "$out/route.txt" &&
  echo "DNS·TCP 경로 확인 완료"
```

완료 문구가 나올 때만 SQL 단계로 진행한다. 실패하면 `route.txt`와 오류 출력을 확인하고 위 경로 검사만 다시 실행한다. `pipefail`은 검사 명령의 실패를 `tee` 뒤에도 전달한다.

[배포 도구](setup.sh)는 서로 다른 자격 증명을 생성하고, ZooKeeper를 준비한 뒤 공식 차트 1.0.0에 작은 클러스터 값과 [접근 설정](values.yaml)을 적용한다. 차트의 JAAS init container가 Secret을 참조한다. TabletServer의 readiness 명령에서도 서버용 Secret으로 SASL에 접속한다. SQL Pod는 각자의 JAAS 파일만 읽는다. 실습 범위에 클러스터 외부 주소, TLS 종단, ZooKeeper 접근 통제나 비밀 회전은 포함하지 않았다.

## 직접 실행

각 호출은 [카탈로그 설정](sql/connect.sql) 뒤에 지정한 SQL 한 파일을 붙이고 별도 SQL Client 프로세스에서 실행한다. Pod 볼륨의 JAAS 구성은 지속되지만 세션과 이전 조회 결과는 재사용하지 않는다. 프로세스당 대기는 최대 100초다. 예상된 거부를 확인한 뒤 다음 명령을 각각 실행한다. SQL Client는 오류가 있어도 종료 코드 0을 반환할 수 있으므로 화면의 예외와 실제 행을 확인한다.

```bash
session() { bash "$base/session.sh" "$out" "$@"; }
session admin initialize 2>&1 | tee "$out/initialize.log"
session admin acl        2>&1 | tee "$out/initial-acl.log"
session invalid describe 2>&1 | tee "$out/invalid.log"
session reader describe  2>&1 | tee "$out/describe.log"
session reader read      2>&1 | tee "$out/before-read.log"
```

[초기화 SQL](sql/initialize.sql)은 빈 테이블을 만들고 이벤트 한 건을 입력한 뒤 한 테이블의 DESCRIBE를 reader에 부여한다. 쓰기는 한 번만 실행한다. 초기 ACL과 메타데이터의 컬럼 이름을 확인한다. invalid는 reader와 같은 사용자 이름으로 서버가 수락하지 않는 별도의 비밀번호를 제시한다. reader의 본래 비밀번호로는 DESCRIBE까지 성공해야 한다. READ를 부여하기 전 행을 읽을 수 없는지 확인한다.

```bash
session admin grant 2>&1 | tee "$out/grant.log"
session admin acl   2>&1 | tee "$out/granted-acl.log"
session reader read 2>&1 | tee "$out/allowed.log"
```

[권한 추가](sql/grant.sql)는 대상 테이블·신원·동작을 명시한다. [목록 조회](sql/acl.sql)에서 reader의 READ를 찾고 실제 SELECT 결과에서 `1 / access-check` 한 행을 찾는다.

```bash
session admin revoke    2>&1 | tee "$out/revoke.log"
session admin acl       2>&1 | tee "$out/revoked-acl.log"
session reader describe 2>&1 | tee "$out/after-describe.log"
session reader read     2>&1 | tee "$out/after-read.log"
```

[회수 SQL](sql/revoke.sql)은 같은 테이블, 같은 reader의 READ만 제거한다. 새 세션에서 DESCRIBE는 유지되고 데이터 조회는 다시 거부되어야 한다. 권한 변경 직후 관찰이 기대와 다르면 관리자가 ACL을 재조회하고 서버 로그에서 반영 시점을 확인한다. 각 단계의 로그를 위 파일명으로 저장했다면 `python3 "$base/verify-results.py" "$out"`로 ACL 목록, 로그인 오류, 두 스키마 조회, 거부 두 건과 허용된 한 행을 함께 확인한다. 각 성공 표의 열·모든 행·SQL 종료 건수를 읽는다. DESCRIBE에서는 두 열의 순서·자료형·나머지 필드를 모두 대조한다. 이 검사는 데이터를 변경하지 않는다. 별도 권한을 추가하기 전에 접속한 컨텍스트·네임스페이스·카탈로그와 요청 신원을 대조한다.

```bash
bash examples/first-deployment/collect-logs.sh "$ctx" fluss-access "$out" \
  coordinator-server-0 tablet-server-0
```

로그 수집에 실패하면 출력에 표시된 디렉터리의 `.err`에서 이유를 확인한다. 필요한 로그를 다시 수집한 뒤, 정리를 결정하면 다음 블록을 실행한다.

```bash
bash "$base/cleanup.sh" "$out"
```

[검증 기록](../../test-results/reader/ch05.md#접속과-권한-회수) · [Fluss 인증](https://fluss.apache.org/docs/1.0/security/authentication/) · [ACL과 작업별 권한](https://fluss.apache.org/docs/1.0/security/authorization/)

# RustFS 원격 로그와 과거 읽기

버킷 하나인 Fluss Log Table의 닫힌 세그먼트를 RustFS에 기록한다. 같은 테이블·버킷·시작 offset을 TabletServer와 RustFS에서 대조하고, 새 SQL Client에서 과거 이벤트를 읽는다.

## 준비

작업 중인 Kubernetes 컨텍스트와 기본 동적 StorageClass, kubectl, Helm 3, Docker, Bash, Python 3이 필요하다. Kubernetes 노드에서 ZooKeeper·RustFS·rc·Fluss 이미지를 받을 수 있어야 한다. RustFS는 전용 1Gi PVC, Fluss는 실습용 임시 로컬 디렉터리를 사용한다. Service는 클러스터 내부에만 공개한다. 아래 명령은 **저장소 루트의 같은 Bash 세션**에서 실행한다.

```bash
ctx=$(kubectl config current-context)
kubectl --context "$ctx" cluster-info
kubectl --context "$ctx" get storageclass
base=examples/rustfs
mkdir -p .local
out=$(mktemp -d "$PWD/.local/remote.XXXXXXXX")
k() { kubectl --context "$ctx" -n fluss-remote "$@"; }
```

이미지를 빌드하기 전에 기본 StorageClass가 `ReadWriteOnce` 1Gi 요청을 동적으로 바인딩할 수 있는지 확인한다. 기본 클래스가 없으면 이 요청과 일치하는 무클래스 PV를 준비하거나 [PVC 명세](rustfs.yaml)의 `spec.storageClassName`에 사용할 클래스 이름을 명시한다.

## 이미지 빌드와 전달

3장 본문에서 왔다면 먼저 저장소 루트에서 `base=examples/rustfs`와 `ctx=$(kubectl config current-context)`를 정한다. 아래 두 경로 중 하나로 이미지를 준비한 뒤 3.2절의 설치로 돌아간다.

[Dockerfile](Dockerfile.flink)은 Flink 2.3.0 이미지에 Fluss 커넥터와 S3 플러그인을 추가한다. 두 JAR의 SHA-256을 고정했다. 기존 Kubernetes에서는 노드가 읽을 수 있는 레지스트리 주소로 바꾼 뒤 빌드·게시한다. 이 장의 세 SQL reader는 같은 이미지를 사용한다.

```bash
export REMOTE_SQL_IMAGE=registry.example.org/books/remote-sql:2.3.0-fluss-1.0.0
kubectl --context "$ctx" get nodes -L kubernetes.io/arch
platforms=linux/amd64
docker buildx build --platform "$platforms" --push -t "$REMOTE_SQL_IMAGE" \
  -f "$base/Dockerfile.flink" "$base" &&
  docker buildx imagetools inspect "$REMOTE_SQL_IMAGE"
```

위의 `platforms`는 amd64 워커의 예다. SQL Pod가 배치될 후보가 모두 arm64이면 `linux/arm64`, 두 아키텍처가 섞여 있으면 `linux/amd64,linux/arm64`를 지원하는 Buildx 빌더를 사용하고 해당 목록을 지정한다. 게시한 이미지의 플랫폼을 후보 노드와 대조한다.

kind에서 실습할 때는 로컬 이미지 경로를 쓰고 해당 클러스터에 적재한다. 전달 도구는 현재 `ctx`와 엔진의 kind가 같은 클러스터인지 확인한다. 적재가 실패하면 표시된 전송 파일을 보존한다.

```bash
export REMOTE_SQL_IMAGE=fluss-ops/remote-sql:2.3.0-fluss-1.0.0
docker build -t "$REMOTE_SQL_IMAGE" -f "$base/Dockerfile.flink" "$base" &&
  bash examples/kind/load-image.sh "$ctx" "$REMOTE_SQL_IMAGE"
```

## 저장소와 Fluss 설치

[배포 스크립트](setup.sh)는 새 네임스페이스 `fluss-remote`를 생성하고 그 UID를 실행 기록에 남긴다. 같은 이름이 이미 사용 중이면 멈춘다. 실습 전용 Secret에 실행마다 무작위 비밀번호를 만들고 [RustFS](rustfs.yaml)와 ZooKeeper를 배포한다. object-client의 `rc mb`로 `fluss` 버킷을 만든 뒤 [차트 값](values.yaml)을 적용한다.

아래 `domain`에는 1장에서 Pod의 DNS 검색 목록으로 확인한 클러스터 도메인을 넣는다. 설치기는 이 값을 ZooKeeper 주소와 두 서버의 광고 주소에 적용한다.

```bash
domain=cluster.local
bash "$base/setup.sh" "$ctx" "$out" "$domain"
k get pods,svc,pvc
k exec object-client -- rc ls lab
```

`s3://fluss/remote-data`는 버킷과 객체 접두사이고 `http://rustfs:9000`은 이 네임스페이스에서 접근할 수 있는 관리 및 토큰 발급용 Service다. 데이터 S3 요청은 같은 Pod를 선택하는 별도 Service `http://rustfs-data:9000`로 보낸다. 새 클러스터용 목록 키 `remote.data.dirs`와 단수 키 `remote.data.dir`을 같은 URI로 지정한다. 차트는 Secret을 서버 Pod에 읽기 전용으로 마운트한다. 서버는 시작 시 파일에서 키를 읽는다. reader는 Fluss가 제공하는 파일시스템 설정과 임시 자격 증명으로 RustFS에 접근한다. RustFS용 STS endpoint와 AssumeRole ARN은 [Fluss 1.0 S3 호환 저장소 문서](https://fluss.apache.org/docs/1.0/maintenance/tiered-storage/filesystems/s3/)를 따른다.

## 입력과 세그먼트 대조

[입력 SQL](sql/write.sql)은 `ops.probe_archive`를 만들고 4096바이트 payload를 가진 이벤트 40개를 10개씩 네 번 기록한다. 쓰기를 반복하려면 실습을 빈 환경에서 다시 시작한다. [관찰 스크립트](observe-storage.sh)는 실제 테이블 ID가 들어간 로컬 디렉터리를 구한 뒤 같은 ID·버킷 0의 원격 객체 키를 조회한다.

```bash
bash "$base/sql-pod.sh" "$ctx" write "$out"
```

실행 도구가 `completed_writes=4`를 출력하면 아래 관찰 명령을 실행한다. 관찰만 반복할 때도 같은 실행 디렉터리를 사용한다.

```bash
bash "$base/wait-storage.sh" "$out"
```

[대기 도구](wait-storage.sh)는 기본 120초 동안 관찰을 반복한다. 마지막 조회가 기한을 지나 끝날 수 있으며 기한을 넘기면 실패를 반환한다. 실패 시 다음 읽기로 진행하기 전에 `$out/storage.txt`와 서버 로그를 확인한다. 성공 출력에서 `remote_offset_zero=yes local_offset_zero=no`를 확인한 뒤 진행한다. offset 0 원격 객체, offset 0 로컬 사본의 부재, 다른 로컬 세그먼트가 남아 있는지를 함께 확인한다. 디렉터리와 파일명은 1.0.0에서 관찰할 구현상의 경로다.

| 실습 전용 설정 | 기본값 | 실습값 | 목적과 영향 |
|---|---|---|---|
| `log.segment.file-size` | 1024m | 16kb | 작은 입력에서 파일을 닫는다. 작은 객체와 I/O 요청이 늘 수 있다. |
| `remote.log.task-interval-duration` | 1min | 2s | 복사 대기 상태를 자주 확인한다. 요청 빈도가 올라간다. |
| `table.log.tiered.local-segments` | 2 | 1 | 과거 로컬 사본을 정리해 원격 읽기를 관찰한다. 과거 범위의 원격 의존성이 커진다. |

운영값은 보존 기간, 로컬 여유 공간, 원격 요청 비용과 복구 목표에 맞춰 결정한다.

## 새 reader로 읽고 접근 장애 대조

[조회 SQL](sql/read.sql)은 가장 이른 offset부터 시작해 유한 배치로 읽는다. 매 호출마다 별도 SQL Client Pod 안에서 로컬 Flink 작업이 실행된다. 세 reader에는 동일한 [S3A 설정](reader-core-site.xml)을 적용한다. Fluss 1.0.0이 사용하는 Hadoop 3.4.3의 기본값인 AWS 시도 한도 5와 S3A 재시도 한도 7을 실습에서 각각 1과 0으로 낮춰 접근 실패 원인을 제한 시간 안에 관찰한다. 일시적인 오류에도 요청이 더 빨리 실패할 수 있다. 운영값은 장애 허용 시간과 재시도 부하에 맞춰 정한다. [Hadoop 3.4.3 기본 설정](https://github.com/apache/hadoop/blob/rel/release-3.4.3/hadoop-common-project/hadoop-common/src/main/resources/core-default.xml) reader의 임시 파일은 공유하지 않는다. [검증기](verify-read.py)는 40개의 offset·이벤트 ID를 검사하고 입력 식으로 계산한 SHA-256과 결과를 대조한다. 결과 표의 모든 행과 SQL 완료 건수가 일치해야 한다. 조회가 성공하면 해당 Pod를 정리한다. 실패하면 출력된 시도별 디렉터리에 `pod-name`과 `errors.log`가 남고, 준비 대기 시간 초과 때는 Pod 상세 정보도 보존한다. 실패 원인을 해결한 뒤 같은 조회 단계를 실행하면 새 Pod를 사용한다. `offline`을 재시도할 때는 아래의 접근 차단·복구 블록을 다시 실행한다.

```bash
bash "$base/sql-pod.sh" "$ctx" healthy "$out"
(
  set -eu
  trap 'bash "$base/storage-access.sh" online "$out" || exit 1' EXIT
  bash "$base/storage-access.sh" offline "$out"
  k get endpointslices -l kubernetes.io/service-name=rustfs \
    -o jsonpath='{.items[*].endpoints[*].conditions.ready}{"\n"}'
  k exec object-client -- rc ls lab
  bash "$base/sql-pod.sh" "$ctx" offline "$out"
)
```

정상 조회의 전체 SQL 표와 행 수는 화면의 `조회 기록`에 표시된 디렉터리의 `sql.log`에 남는다. 장애 단계의 `remote_access_failure_observed`는 `$out/offline/download-error.txt`에 대상 객체의 접근 실패를 기록했다는 뜻이다. `mode=online`과 준비 주소는 데이터 경로가 복원됐다는 뜻이다. 두 결과를 확인한 뒤 새 reader로 다시 읽는다. 장애 관찰이 실패하면 해당 시도의 로그를 확인하고 차단·장애 조회 블록을 다시 실행한다. 장애 관찰에 성공했지만 경로 복원에 실패했다면 `bash "$base/storage-access.sh" online "$out"`으로 경로 복원만 다시 실행한다.

```bash
bash "$base/sql-pod.sh" "$ctx" recovered "$out"
```

[접근 제어 스크립트](storage-access.sh)는 Service selector를 바꾸고 준비된 EndpointSlice 주소의 소실·복귀를 최대 40초 관찰한다. RustFS Pod와 PVC는 유지한다. STS용 `rustfs`에 준비된 주소가 남았는지 확인하고, 관리용 클라이언트에서는 버킷 목록을 읽는다. 토큰 발급을 따로 시험하려면 해당 자격 증명 요청의 응답을 수집해야 한다. reader 로그의 **동일한 예외**에서 세그먼트 다운로드와 `rustfs-data:9000` 연결 실패를 함께 찾아 기록한다. reader가 요청을 재시도하면 증거를 확보한 시점에 그 Pod의 SQL 프로세스를 종료한다. 읽기만 늦어졌다면 다운로드 실패로 판정할 수 없다. 장애 판정에 실패해도 online 단계로 접근을 복구한 뒤 해당 실행의 로그를 확인한다. 복구 후에는 최초 조회와 offset·이벤트 ID·해시 전체가 일치해야 한다.

## 정리

실습 네임스페이스와 그 PVC를 삭제하기 전에 필요한 로그를 호스트에 저장한다. 네임스페이스 전체가 정리 범위이므로 이 실습의 리소스만 배치한다.

```bash
bash examples/first-deployment/collect-logs.sh "$ctx" fluss-remote "$out" \
  tablet-server-0 deployment/rustfs
```

로그 수집에 실패하면 출력에 표시된 디렉터리의 `.err`에서 이유를 확인한다. 필요한 로그를 다시 수집한 뒤, 정리를 결정하면 다음 블록을 실행한다.

```bash
bash "$base/cleanup.sh" "$out"
```

실행 후 공유할 로그에는 Secret·토큰이 포함됐는지 먼저 확인한다.

[macOS·Colima 실행 기록과 장애 진단](../../test-results/reader/ch03.md)

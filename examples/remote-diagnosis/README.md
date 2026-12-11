# 원격 읽기 장애의 범위를 좁히기

같은 테이블·버킷에서 닫힌 원격 로그와 로컬에 남은 최근 로그를 독립된 SQL Client로 조회한다. 원격 데이터용 Service의 연결을 차단하고 두 조회와 관리용 Service의 결과를 비교한다. 3장과 같은 종류의 장애에 읽기 범위를 달리한 대조군을 둔다.

## 전용 클러스터와 이미지

[부록의 작은 kind 구성](../../docs/kind.md), Docker, Bash, kubectl, Helm 3, Python 3.9 이상과 기본 StorageClass가 필요하다. 단일 노드, 내부 Service, RustFS용 1Gi PVC를 사용한다. 새 터미널 복구를 포함한 본문 실행은 4 CPU·8GiB Colima VM에서, 이전 정상·차단·복구 실행은 3 CPU·5GiB VM에서 확인했다. 기존 클러스터에서 장애를 실행하려면 실습 전용 클러스터인지 확인한다. 저장소 루트의 같은 Bash에서 아래 명령으로 [3장의 reader 이미지](../rustfs/README.md)를 빌드하고 노드에 적재한다.

```bash
set -euo pipefail
base=examples/remote-diagnosis
shared=examples/rustfs
mkdir -p .local
out=$(mktemp -d "$PWD/.local/remote-diagnosis.XXXXXXXX")
lab=fluss-diag-$(date +%H%M%S)
export KUBECONFIG="$out/kubeconfig"
ctx=kind-$lab
printf '실행 디렉터리 %s\n실습 클러스터 %s\n' "$out" "$lab"
kind create cluster --name "$lab" --config examples/kind/small.yaml \
  --image kindest/node:v1.36.4 --kubeconfig "$KUBECONFIG" --wait 180s
bash examples/kind/dedicated.sh record "$out" diag
export REMOTE_SQL_IMAGE=fluss-ops/remote-sql:2.3.0-fluss-1.0.0
docker build -t "$REMOTE_SQL_IMAGE" -f "$shared/Dockerfile.flink" "$shared"
arch=$(kubectl --context "$ctx" get node -o jsonpath='{.items[0].status.nodeInfo.architecture}')
docker save --platform "linux/$arch" "$REMOTE_SQL_IMAGE" -o "$out/reader.tar"
kind load image-archive "$out/reader.tar" --name "$lab"
```

노드는 Fluss 1.0.0, ZooKeeper 3.9.2, RustFS 1.0.0-beta.12, rc v0.1.36 이미지를 받아야 한다. 노드에서 레지스트리에 접근할 수 없으면 호스트에 받은 네 이미지를 reader와 같은 방식으로 함께 적재한다. 여기서 준비를 마쳤다. 본문을 따라가는 독자는 **11.1절의 배포 명령**으로 돌아간다.

## 배포와 기준 데이터

아래는 README만 따라갈 때의 배포와 입력이다. 한 실행에서 한 번 수행한다. setup.sh가 새 네임스페이스의 UID를 기록하고, 이어지는 SQL이 40행을 쓴다.

```bash
bash "$shared/setup.sh" "$ctx" "$out"
bash "$shared/sql-pod.sh" "$ctx" write "$out"
```

입력을 멈춘 상태에서 RustFS의 원격 경로와 TabletServer의 로컬 경로를 같은 테이블 ID·버킷으로 비교한다. `wait-layout.sh`는 원격에 시작 offset 0인 세그먼트가 있고, 로컬에는 모든 원격 시작 offset보다 뒤에서 시작하는 세그먼트 하나가 남을 때까지 조회한다. 새 조회를 시작할 수 있는 기한은 120초다. 원격 세그먼트의 개수와 시작점은 실행마다 달라질 수 있다. 기준 SQL은 offset·이벤트 ID·커밋 시각 40건을 읽고, 실제 로컬 시작 offset에 해당하는 커밋 시각을 두 읽기 구간의 경계로 저장한다. 과거·최근 조회의 반환 행도 기준 결과와 대조한다. 이 실습은 [3장의 네 번의 입력](../rustfs/sql/write.sql)을 사용한다.

```bash
bash "$base/wait-layout.sh" "$out"
probe() { python3 "$base/probe.py" "$out" "$@"; }
probe before baseline
probe before history
probe before recent
```

## 증상과 진단 근거

각 호출은 새 Pod를 만들고 한 번만 실행한다. SQL 본문은 [과거](sql/history.sql)와 [최근](sql/recent.sql)을 비교한다. 실행기는 기준 표본의 실제 시각을 BOUNDARY_MS에 넣고 실행한 SQL, 출력, Pod UID를 호스트에 남긴다. Pod 준비의 상한은 150초, SQL은 100초 뒤 종료 신호를 보내고 5초 뒤 강제 종료한다. 3장에서 사용한 동일한 S3A 실습 설정을 적용한다(최대 시도 5→1, 재시도 7→0). 연결 오류를 더 빨리 관찰하기 위한 값이다. 일시적 실패를 흡수할 여지는 줄어든다.

차단과 복원에서 준비 주소가 전환되는지 각각 40초를 기준으로 확인한다. 장애 표본 수집과 경로 복원이 모두 성공해야 완료 메시지가 나온다.

```bash
if (
  set -o pipefail
  trap 'bash "$shared/storage-access.sh" online "$out" || exit 1' EXIT
  bash "$shared/storage-access.sh" offline "$out" &&
    probe incident history && probe incident recent &&
    cat "$out/incident-history/download-error.txt" &&
    bash "$base/observe-route.sh" "$out" | tee "$out/route-incident.txt"
); then
  printf '%s\n' '장애 표본 수집과 데이터 경로 복원 완료'
else
  printf '%s\n' '장애 표본 수집 또는 경로 복원 실패. 출력과 기록을 확인하세요.' >&2
fi
```

과거 쿼리의 다운로드 예외에서 테이블 ID·Fluss 버킷 0·세그먼트 파일명, `getFileStatus`가 조회한 S3 객체, 데이터 endpoint의 연결 오류를 함께 확인한다. S3 버킷은 `fluss`이고 해당 객체 키는 기준 표본 `storage.txt`의 원격 목록에 있어야 한다. 이 예외를 수집하면 해당 Pod의 SQL 프로세스를 종료한다. 종료 코드만으로 오류의 원인을 판정하지 않는다. 정상 조회에서는 SQL 표의 열, 모든 행과 완료 행수를 확인한다. 최근 조회는 중단 중에도 기준 표본의 같은 offset·ID 쌍을 모두 반환해야 한다. 관리용 rustfs와 데이터용 rustfs-data의 준비된 주소 수, rc의 버킷 목록, reader의 오류 주소를 함께 읽는다. 복구 뒤에는 두 범위가 모두 기준값과 같아야 한다.

단계가 실패하면 SQL Client 출력과 해당 단계 디렉터리를 보존한다. 복구 후 조회가 중단되면 아래 재시도 절차로 실패한 시도를 보존한다.

## 새 터미널에서 복구

위 블록에서 완료 메시지가 나오면 다음 절의 준비 주소 확인으로 진행한다. 같은 셸에서 경로 복원만 다시 시도하려면 아래 selector 복원 블록으로 바로 이동한다. 원래 터미널이 끊겼다면 새 Bash에서 저장소 루트로 이동한다. 목록에서 처음에 만든 클러스터 이름과 일치하는 컨텍스트를 찾는다. 복구 요청은 해당 실행의 kubeconfig로 Kubernetes API에 직접 보낸다.

```bash
grep -H '^kind-fluss-diag-' .local/remote-diagnosis.*/kube-context
```

예를 들어 선택한 실습이 `fluss-diag-123456`이면 파일 내용은 `kind-fluss-diag-123456`이다. 아래 첫 줄을 그 파일이 있는 실제 디렉터리로 바꾼다. 복구 스크립트는 실습 네임스페이스 UID가 기록과 일치할 때만 데이터용 Service를 수정하고 준비 주소가 생길 때까지 최대 40초 기다린다. 이미 복원됐다면 같은 명령이 현재 주소를 반환한다.

```bash
out="$PWD/.local/remote-diagnosis.XXXXXXXX"
export KUBECONFIG="$out/kubeconfig"
ctx=$(cat "$out/kube-context")
lab=${ctx#kind-}
base=examples/remote-diagnosis
shared=examples/rustfs
probe() { python3 "$base/probe.py" "$out" "$@"; }
```

**데이터용 Service의 selector 복원.** 위에서 확인한 실행 기록을 사용한다.

```bash
if ! bash "$shared/storage-access.sh" online "$out"; then
  printf '%s\n' '경로 복원 실패. 대상 Service와 실행 기록을 확인하세요.' >&2
fi
```

전용 reader 이미지에 다른 태그를 사용했다면 처음 사용한 `REMOTE_SQL_IMAGE`도 다시 export한다.

## 복구 후 조회

데이터용 Service와 관리용 Service에 같은 준비 주소가 있는지 확인한다. 두 조회는 새 reader에서 기준 표본의 같은 offset·ID 쌍을 대조한다.

```bash
if ! (
  set -o pipefail
  bash "$base/observe-route.sh" "$out" | tee "$out/route-restored.txt"
); then
  printf '%s\n' '경로 관찰 실패. Service 상태를 확인하세요.' >&2
fi
```

두 Service가 같은 준비 주소 목록을 표시하고 주소가 하나 이상 있으면 복구 조회를 실행한다. 과거 조회가 실패하면 최근 조회는 시작하지 않는다.

```bash
if ! probe after history; then
  printf '%s\n' '과거 조회 실패. 저장된 오류와 재시도 조건을 확인하세요.' >&2
elif ! probe after recent; then
  printf '%s\n' '최근 조회 실패. 저장된 오류와 재시도 조건을 확인하세요.' >&2
fi
```

장애 중의 SQL 표본 둘과 경로 기록까지 수집했으면 전체 판정을 실행한다. 중단으로 표본이 빠졌다면 복구 조회 결과와 누락된 단계를 따로 남긴다. 완료된 단계의 `result.json`은 그대로 둔다.

```bash
python3 "$base/verify.py" "$out"
```

복구 후 reader Pod 생성·준비·SQL 중 한 단계가 실패하면 어느 구간의 결과가 빠졌는지 확인한다. 예를 들어 `after-history/`가 있고 `result.json`이 없다면 다음 명령으로 그 구간만 다시 읽는다. 실패한 시도의 SQL과 reader 이름은 `after-history.failed-…/`에 남는다. 두 터미널에서 같은 구간을 실행 중이거나 성공한 결과가 있으면 재시도는 중단된다.

```bash
if ! probe after history --retry; then
  printf '%s\n' '과거 조회 재시도 실패. 이번 시도의 오류를 확인하세요.' >&2
fi
```

과거 재시도가 성공했고 최근 조회를 아직 시작하지 않았다면 `probe after recent`를 실행한다. 최근 조회의 미완료 시도가 남았으면 `probe after recent --retry`를 사용한다. 복구 후 두 조회와 장애 중 SQL 표본·경로 기록이 모두 있으면 전체 판정을 실행한다.

## 정리

새 터미널에서는 부록에서 사용한 Docker 엔진을 다시 선택한다. 예를 들어 macOS 기본 Colima 프로필을 썼다면 `export DOCKER_CONTEXT=colima` 후 `kind get clusters`에 `$lab`이 있는지 확인한다.

```bash
if ! bash examples/first-deployment/collect-logs.sh "$ctx" \
    fluss-remote "$out" tablet-server-0 deploy/rustfs; then
  printf '%s\n' '로그 수집 일부 실패. 표시된 디렉터리의 오류를 확인하세요.' >&2
fi
```

성공한 로그와 실패한 요청의 `.err` 파일을 확인한다. 필요한 로그를 확보했거나 누락 사유를 기록하고 마치기로 결정한 뒤 전용 클러스터를 삭제한다.

```bash
bash examples/kind/dedicated.sh delete "$out" diag
```

정리 도구는 시작할 때 저장한 Docker 엔진 ID·kube-system UID를 대조하고 전용 네임스페이스 정리가 성공한 뒤 kind를 삭제한다. API 조회 또는 식별자 대조가 실패하면 해당 클러스터와 기록을 남긴다.

호스트의 SQL 출력·관찰 파일은 보존된다. [독립 reader 7개의 판정 결과](../../test-results/remote-diagnosis/2026-12-10-kind-fresh-shell/check.txt) · [새 터미널 복구 기록](../../test-results/reader/ch11.md#새-터미널에서-경로-복원)

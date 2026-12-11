# 여러 워커의 서버와 버킷 배치 대조

스케줄 가능한 호스트 이름이 서로 다른 워커 세 대, 클러스터 DNS, 네임스페이스 관리·Pod 조회·exec 권한, Bash, Helm 3, kubectl, Python 3이 필요하다. Fluss와 ZooKeeper는 실습 전용 네임스페이스의 임시 스토리지를 쓴다. 세 TabletServer가 뜨기 전에 테이블을 만들지 않는다. 장을 독립 실행하며 2·3장의 저장소를 사용하지 않는다. 아래 명령은 저장소 루트에서 같은 Bash 세션을 사용한다.

## 클러스터와 실행 기록

기존 클러스터에서는 대상으로 정한 컨텍스트와 스케줄 가능한 노드의 hostname 레이블 및 taint를 확인한다. 각 호스트에 다른 Pod들까지 수용할 CPU·메모리 여유가 있어야 한다. kind에서는 부록의 [세 워커 클러스터로 전환하기](../../docs/kind.md#세-워커-클러스터로-전환하기) 절차로 독립 kubeconfig와 [워커 세 대 구성](../kind/multi-worker.yaml)을 준비한다. 네 줄 모두 Ready인지 확인한 터미널에서 이어 간다. 검증 환경은 macOS Colima 4 CPU·8GiB, 단일 Linux VM이었다. 워커 세 대가 해당 자원을 공유한다.

```bash
ctx=$(kubectl config current-context)
kubectl --context "$ctx" cluster-info
kubectl --context "$ctx" get nodes -L kubernetes.io/hostname
ns=fluss-placement
base=examples/worker-placement
first=examples/first-deployment
k() { kubectl --context "$ctx" -n "$ns" "$@"; }
mkdir -p .local
out=$(mktemp -d "$PWD/.local/worker-placement.XXXXXXXX")
printf '%s\n' "$ctx" > "$out/kube-context"
k create namespace "$ns" -o jsonpath='{.metadata.uid}' > "$out/namespace-uid"
```

새 네임스페이스 생성이 성공했을 때만 다음으로 진행한다. 이후 이 네임스페이스의 모든 리소스와 데이터가 정리 대상이다.

## ZooKeeper 준비

Fluss의 릴리스 이름을 `fluss`로 고정한다. 같은 릴리스의 TabletServer만 세도록 [values](values.yaml)의 anti-affinity가 `app.kubernetes.io/instance: fluss`와 `app.kubernetes.io/component: tablet`을 선택한다. 배포 후 실제 Pod의 레이블과 노드를 비교한다.

```bash
k apply -f "$first/zookeeper.yaml"
k rollout status deployment/zk-zookeeper --timeout=150s
k exec deploy/zk-zookeeper -- cat /etc/resolv.conf
```

4장 본문을 따라가는 독자는 여기서 4.2절의 Helm 설치로 돌아간다. 이 README만으로 진행하면 다음 블록을 사용한다.

## Fluss 배포

ZooKeeper Pod의 DNS 검색 목록에서 `fluss-placement.svc.` 뒤의 클러스터 도메인을 확인해 아래 `domain`에 지정한다. 공식 차트의 기본값인 `cluster.local`과 다르면 1장의 후처리기가 ZooKeeper와 두 Fluss 서버 주소에 이 도메인을 반영한다.

```bash
charts=https://downloads.apache.org/fluss/helm-chart
domain=cluster.local
opts=(-f "$base/values.yaml")
if [[ $domain != cluster.local ]]; then
  opts+=(--post-renderer "$first/cluster-domain.sh")
  opts+=(--post-renderer-args "$ns" --post-renderer-args "$domain")
fi
helm install fluss fluss --repo "$charts" --version 1.0.0 \
  --kube-context "$ctx" --namespace "$ns" "${opts[@]}" \
  --wait --timeout 5m
k get statefulsets
k get pods -l app.kubernetes.io/instance=fluss -o wide
```

## SQL Client 준비

1장의 Dockerfile로 클라이언트 이미지를 빌드한다. 준비 단계에서 설정한 `first=examples/first-deployment`는 이미지 소스 경로이고, `base=examples/worker-placement`는 4장의 SQL과 배치 관찰 도구 경로다. 아래 두 블록 중 해당 환경의 하나를 실행한다.

기존 Kubernetes 클러스터에서는 모든 후보 노드가 읽을 수 있는 레지스트리로 이미지 이름을 바꾸고, 노드 아키텍처에 맞게 빌드해 게시한다.

```bash
client_image=registry.example.org/books/flink-sql:2.3.0-fluss-1.0.0
kubectl --context "$ctx" get nodes -L kubernetes.io/arch
platforms=linux/amd64
docker buildx build --platform "$platforms" --push -t "$client_image" \
  -f "$first/Dockerfile.flink" "$first" &&
  docker buildx imagetools inspect "$client_image"
```

위의 `platforms`는 amd64 워커의 예다. SQL Pod가 배치될 후보가 모두 arm64이면 `linux/arm64`, 두 아키텍처가 섞여 있으면 `linux/amd64,linux/arm64`를 지원하는 Buildx 빌더를 사용하고 해당 목록을 지정한다. 게시한 이미지의 플랫폼을 후보 노드와 대조한다.

로컬 kind에서는 새로 만든 아카이브에 노드와 같은 플랫폼의 이미지만 저장해 적재한다. 전달 도구가 `ctx`로 대상 kind를 확인한다. 빌드 호스트와 노드의 아키텍처가 같은 환경을 기준으로 한다.

```bash
client_image=fluss-ops/flink-sql:2.3.0-fluss-1.0.0
docker build -t "$client_image" -f "$first/Dockerfile.flink" "$first" &&
  bash examples/kind/load-image.sh "$ctx" "$client_image"
```

모든 환경에서 클라이언트 이미지를 Pod 명세에 대입한다. 매니페스트에서 이름과 이미지를 확인하고 적용한다.

```bash
k set image --local -f "$first/flink-client.yaml" \
  "flink-client=$client_image" -o yaml > "$out/flink-client.yaml"
k apply -f "$out/flink-client.yaml"
k wait --for=condition=Ready pod/flink-client --timeout=150s
```

4.3절에서 왔다면 클라이언트 Pod의 Ready를 확인한 뒤 본문으로 돌아가 테이블을 한 번 생성한다.

## 쓰기, 조회, 배치 대조

[입력 SQL](sql/create-and-write.sql)을 한 번만 실행한다. 새 데이터베이스와 3개 버킷·복제 계수 2인 테이블을 만들고 한 행을 쓴다. 쓰기 완료 메시지가 나오면 [읽기 SQL](sql/read.sql)을 새 세션에서 실행해 `101 | worker-check` 한 행을 확인한다. SQL Client는 로그에도 오류를 출력하므로 각 단계의 메시지를 읽는다.

```bash
set -o pipefail
sql_file() {
  k exec -i flink-client -- timeout --kill-after=5s 180s \
    /opt/flink/bin/sql-client.sh -f /dev/stdin < "$1"
}
sql_file "$base/sql/create-and-write.sql" 2>&1 | tee "$out/write.log"
sql_file "$base/sql/read.sql" 2>&1 | tee "$out/read.log"
k get pods -o wide | tee "$out/pods.txt"
python3 "$base/observe.py" "$ctx" | tee "$out/placement.txt"
```

[관찰 도구](observe.py)는 이 실습에서 준비한 ZooKeeper의 `ls`·`get`과 Kubernetes의 Pod 조회만 사용한다. 개별 kubectl 호출에 최대 18초를 두고 배치를 한 번 조회한다. Fluss의 등록 리스너에 들어간 Pod DNS 이름으로 노드를 찾고, 테이블 ID를 알아낸 뒤 버킷 할당과 리더·ISR을 대조한다. `distinct_workers`는 버킷마다 사본이 있는 서로 다른 워커의 수다. 워커 이름이 필요하면 같은 출력의 서버 ID별 노드 목록에서 찾는다. 세 서버가 다른 워커에 있고 각 버킷의 복제본 두 개가 서로 다른 워커에 있으며 리더가 ISR에 속하고 ISR·할당 집합이 일치할 때 0을 반환한다. Pod·서버 ID·리더 조합은 실행마다 달라질 수 있다.

테이블 생성 직후에는 복제본이 합류하는 중일 수 있다. 첫 조회에서 할당과 ISR이 다르면 관찰 시각을 기록하고 명령을 한 번 더 실행한다. 두 번째 조회에서도 차이가 남으면 표와 해당 버킷의 리더·팔로워 로그를 남긴다. 스케줄링에서 멈췄다면 해당 Pod의 `kubectl describe` 하단 이벤트와 노드의 taint·가용 자원·hostname 레이블을 먼저 본다.

## 로그 보존과 정리

```bash
bash examples/first-deployment/collect-logs.sh "$ctx" fluss-placement "$out" \
  coordinator-server-0 tablet-server-{0,1,2}
```

로그 수집에 실패하면 출력에 표시된 디렉터리의 `.err`에서 이유를 확인한다. 필요한 로그를 다시 수집한 뒤, 정리를 결정하면 다음 블록을 실행한다.

```bash
bash "$base/cleanup.sh" "$out"
```

실행 기록의 UID를 확인한 네임스페이스만 삭제한다. 직접 만든 전용 kind는 부록 절차로 제거한다. 실행 결과와 로그는 호스트에 남는다. [실행 기록](../../test-results/reader/ch04.md#첫-배치)

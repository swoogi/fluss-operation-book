# 기존 Kubernetes에 첫 Fluss 배포

빈 전용 네임스페이스에 ZooKeeper와 Fluss 1.0.0을 설치한다. 클러스터 안의 Flink SQL Client가 이벤트 한 건을 기록한 뒤 새 SQL 세션으로 다시 읽는다. 실습용 단일 복제본과 임시 볼륨을 사용한다. 정리 시 이 네임스페이스의 테이블과 데이터를 함께 삭제한다.

## 시작 조건과 실행 범위

작업 중인 Kubernetes 컨텍스트, kubectl, Helm 3, 이미지 준비용 Docker를 사용한다. 같은 Bash 세션에서 운영서 저장소 루트를 작업 디렉터리로 사용한다. 클러스터 DNS와 기본 Pod 통신, ZooKeeper·Fluss 이미지 접근, 전용 네임스페이스 생성과 삭제 권한이 필요하다. 아래 `ctx`가 의도한 대상인지 서버 주소와 함께 확인한다.

```bash
ctx=$(kubectl config current-context)
kubectl --context "$ctx" cluster-info
ns=fluss-first
base=examples/first-deployment
mkdir -p .local
run_dir=$(mktemp -d "$PWD/.local/first-deployment.XXXXXX")
printf '%s\n' "$ctx" > "$run_dir/kube-context"
k() { kubectl --context "$ctx" -n "$ns" "$@"; }
```

아래 명령은 새 네임스페이스를 만들었을 때만 UID를 기록한다. 이름이 이미 사용 중이거나 UID를 기록할 수 없으면 여기서 멈춘다. 새로 만든 실습 공간은 도중에 실패했을 때도 같은 기록으로 정리할 수 있다. 실습 중에는 이 이름을 다른 작업에 사용하지 않는다.

```bash
kubectl --context "$ctx" create namespace "$ns" -o jsonpath='{.metadata.uid}' \
  > "$run_dir/namespace-uid"
```

## 단일 ZooKeeper와 Fluss 배포

차트 밖에서 ZooKeeper 서버와 `zk-zookeeper` Service를 먼저 배포한다. 공식 차트의 기본 ZooKeeper 주소에는 이 서비스 이름과 릴리스 네임스페이스가 쓰인다. ZooKeeper Pod가 준비되면 검색 목록에서 `$ns.svc.` 다음의 DNS 도메인을 확인한다.

```bash
k apply -f "$base/zookeeper.yaml"
k rollout status deployment/zk-zookeeper --timeout=120s
k exec deploy/zk-zookeeper -- cat /etc/resolv.conf
```

아래 `domain`을 방금 확인한 값으로 설정한다. 다른 도메인을 쓰는 클러스터에서는 예제의 Helm 후처리기가 이 실습의 ZooKeeper 주소와 두 서버의 광고 주소를 함께 바꾼다. 설치할 매니페스트를 먼저 렌더링해 세 주소의 도메인을 확인한다.

```bash
domain=cluster.local
repo=https://downloads.apache.org/fluss/helm-chart
chart=(fluss --repo "$repo" --version 1.0.0)
opts=(-n "$ns" -f examples/helm/values-small.yaml)
if [[ $domain != cluster.local ]]; then
  opts+=(--post-renderer "$base/cluster-domain.sh")
  opts+=(--post-renderer-args "$ns" --post-renderer-args "$domain")
fi
helm template fluss "${chart[@]}" "${opts[@]}" > "$run_dir/rendered.yaml"
grep -E 'zookeeper.address:|ADVERTISED_LISTENERS="CLIENT' \
  "$run_dir/rendered.yaml"
```

전용 ZooKeeper의 주소는 `zk-zookeeper.$ns.svc.$domain:2181`로 끝나고 각 서버의 CLIENT 주소는 같은 도메인의 9124 포트를 사용해야 한다. 세 줄을 대조했으면 같은 옵션으로 릴리스를 설치한다. 후처리기는 이번 릴리스에 적용되므로 업그레이드할 때도 같은 옵션을 지정한다. 새 릴리스의 기본 도메인은 `cluster.local`이다. 3장 설치기에서는 확인한 도메인을 세 번째 인수로 전달한다. 5장 설치기는 도메인을 자동으로 읽으며 세 번째 인수로 직접 지정할 수도 있다. Helm을 직접 호출하는 장에서는 해당 네임스페이스와 도메인으로 세 주소를 다시 렌더링한다.

```bash
helm install fluss "${chart[@]}" "${opts[@]}" \
  --kube-context "$ctx" --wait --timeout 4m
k get sts,pods,svc | tee "$run_dir/resources.txt"
```

CoordinatorServer와 TabletServer의 StatefulSet이 각각 `1/1`인지, 두 Pod가 같은 네임스페이스의 headless Service를 통해 주소를 얻었는지 확인한다. TabletServer의 로그에는 등록 결과가 남는다. 대기 제한에 걸리면 `k get events --sort-by=.metadata.creationTimestamp`, `k describe pod tablet-server-0`, `k logs coordinator-server-0`로 이미지·DNS·준비 문제를 구별한다.

## 이미지 빌드와 전달

이 절을 새 셸에서 직접 열었다면 저장소 루트에서 `base=examples/first-deployment`와 `ctx=$(kubectl config current-context)`를 설정하고 대상 컨텍스트를 확인한다.

[Dockerfile](Dockerfile.flink)은 버전을 고정한 공식 Flink 이미지에 해당 버전용 Fluss 커넥터 JAR를 추가한다. JVM과 SQL 도구는 Pod에서 실행한다. 기존 Kubernetes에서는 노드가 읽을 수 있는 레지스트리 경로로 `client_image`를 바꾸고 이미지를 빌드·게시한다. 아래 두 빌드 경로 중 하나를 선택한다. 본문 1.4절에서 왔다면 빌드·전달 후 본문으로 돌아간다. 다른 CPU 아키텍처에서 빌드한다면 노드 아키텍처에 맞는 이미지를 준비한다. 아래 `registry.example.org`는 본인의 레지스트리로 교체할 예시 주소다.

```bash
client_image=registry.example.org/books/flink-sql:2.3.0-fluss-1.0.0
kubectl --context "$ctx" get nodes -L kubernetes.io/arch
platforms=linux/amd64
docker buildx build --platform "$platforms" --push -t "$client_image" \
  -f "$base/Dockerfile.flink" "$base" &&
  docker buildx imagetools inspect "$client_image"
```

위의 `platforms`는 amd64 워커의 예다. SQL Pod가 배치될 후보가 모두 arm64이면 `linux/arm64`, 두 아키텍처가 섞여 있으면 `linux/amd64,linux/arm64`를 지원하는 Buildx 빌더를 사용하고 해당 목록을 지정한다. 게시한 이미지의 플랫폼을 후보 노드와 대조한다.

로컬 kind에 재현하는 경우에는 위 레지스트리 단계 대신 로컬 이미지를 해당 클러스터에 적재한다. 전달 도구는 `ctx`에서 클러스터 이름을 얻고 현재 엔진의 `kube-system` UID와 대조한다. 적재에 실패하면 표시된 전송 파일 경로와 오류를 확인한다. ZooKeeper와 Fluss 공개 이미지는 Kubernetes에서 가져온다. 부록의 기본 컨텍스트 이름은 `kind-클러스터이름`이다. 아래 `docker save --platform`은 Docker API 1.48 이상에서 지원한다. `docker version`에서 클라이언트와 엔진의 API 버전을 확인한다. [Docker image save](https://docs.docker.com/reference/cli/docker/image/save/#platform)

```bash
client_image=fluss-ops/flink-sql:2.3.0-fluss-1.0.0
docker build -t "$client_image" -f "$base/Dockerfile.flink" "$base" &&
  bash examples/kind/load-image.sh "$ctx" "$client_image"
```

## 클라이언트 Pod 배포

로컬 파일에서 지정한 이미지 이름을 대입해 Pod 매니페스트를 만들어 확인하고 적용한다.

```bash
kubectl set image --local -f "$base/flink-client.yaml" \
  "flink-client=$client_image" -o yaml > "$run_dir/flink-client.yaml"
k apply -f "$run_dir/flink-client.yaml"
k wait --for=condition=Ready pod/flink-client --timeout=120s
```

## 쓰기와 유한 읽기

각 명령은 별도의 SQL 세션이다. `execution.target=local`과 병렬도 1로 클라이언트 Pod 안에서 작은 Flink 작업을 실행한다. `coordinator-server-hs:9124`를 통해 Fluss 클라이언트 리스너에 접속한다. DDL과 INSERT를 함께 수행하는 첫 파일은 비어 있는 초기 환경에서 한 번 실행한다. SQL Client의 메시지와 반환 행을 확인한다. 파이프라인의 종료 코드는 Bash의 `pipefail`을 사용해 보존한다.

```bash
set -o pipefail
k exec -i flink-client -- timeout --kill-after=5s 180s \
  /opt/flink/bin/sql-client.sh -f /dev/stdin \
  < "$base/sql/01-write.sql" 2>&1 | tee "$run_dir/write.log"
```

쓰기 완료 메시지를 확인한 뒤 조회한다. 읽기 세션의 `execution.runtime-mode=batch`는 현 시점의 데이터를 유한 조회한다. 기대 결과는 `event_id=1`, `note=first-write`인 한 행이다. 반복 확인에는 읽기 파일만 실행한다.

```bash
k exec -i flink-client -- timeout --kill-after=5s 180s \
  /opt/flink/bin/sql-client.sh -f /dev/stdin \
  < "$base/sql/02-read.sql" 2>&1 | tee "$run_dir/read.log"
```

## 정리

필요한 서버 로그와 출력을 호스트에 저장한 뒤 실행 기록의 컨텍스트와 UID에 해당하는 전용 네임스페이스를 정리한다. 로컬 kind 클러스터의 수명은 그 클러스터를 만든 환경 준비 절차에서 관리한다.

```bash
bash examples/first-deployment/collect-logs.sh "$ctx" fluss-first "$run_dir" \
  coordinator-server-0 tablet-server-0
```

로그 수집에 실패하면 출력에 표시된 디렉터리의 `.err`에서 이유를 확인한다. 필요한 로그를 다시 수집한 뒤, 정리를 결정하면 다음 블록을 실행한다.

```bash
bash "$base/cleanup.sh" "$run_dir"
```

[실행 기록](../../test-results/reader/ch01.md) · [공식 Helm 차트 배포 문서](https://fluss.apache.org/docs/1.0/install-deploy/deploying-with-helm/)

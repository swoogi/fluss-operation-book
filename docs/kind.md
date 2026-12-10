# 로컬 실습 환경 · Local kind setup

macOS에서는 Colima 프로필의 Docker 컨텍스트를, Windows에서는 WSL 2 Ubuntu의 Linux Docker Engine을 사용한다. Run these commands in Bash from the repository root. Install Docker with Buildx, kind, kubectl, [Helm 3](https://helm.sh/docs/v3/intro/install/) and Python 3.9+. The labs use Docker API 1.48 or later for platform-specific image archives.

```bash
docker context ls
docker info
docker buildx version
helm version --short
```

Colima가 실행 중인데 Docker가 다른 엔진을 가리키면 프로필의 이름을 확인한다. For the default Colima profile, run `export DOCKER_CONTEXT=colima` in this shell and retry `docker info`.

이 책의 Kubernetes 1.36.4 노드에는 Helm 3.21.x 또는 3.22.x를 사용한다. For a different cluster, match its Kubernetes **server** version and the Helm minor version against the [Helm support matrix](https://helm.sh/docs/v3/topics/version_skew/). Chapter 8 used [Helm 3.22.2 with Kubernetes 1.36.4](../test-results/scale-rebalance/2026-12-10-kind-paste/versions.txt). The original Helm 3.18.6 run succeeded outside its supported Kubernetes range.

## 단일 노드 / Single node

새 실습마다 아래 블록으로 독립된 이름과 kubeconfig를 만든다. Start each cluster with a fresh name and its own kubeconfig.

```bash
lab="fluss-ch01-$(date +%Y%m%d%H%M%S)-$$"
mkdir -p .local
preface_dir="$PWD/.local/$lab"
mkdir "$preface_dir"
export KIND_EXPERIMENTAL_PROVIDER=docker
export KUBECONFIG="$preface_dir/kubeconfig"
```

작은 환경을 사용할 때 실행한다. Run this for the single-node labs.

```bash
bash examples/kind/owned-nodes.sh create "$preface_dir" "$lab" \
  --config examples/kind/small.yaml --wait 180s
```

## 세 워커 클러스터로 전환하기

4·8·9장은 위의 이름·kubeconfig 준비 블록 뒤에 이 생성 명령을 사용한다. For chapters 4, 8 and 9, use the fresh name and kubeconfig setup above and select this three-worker configuration.

```bash
bash examples/kind/owned-nodes.sh create "$preface_dir" "$lab" \
  --config examples/kind/multi-worker.yaml --image kindest/node:v1.36.4 \
  --wait 180s
```

생성 도구는 Docker 엔진 ID와 생성된 노드 ID를 `$preface_dir/kind-identity/`에 보관한다. If initialization fails, retained nodes can be identified from the same run directory and their logs collected before cleanup. Cleanup checks the engine and the recorded container IDs, removes the identified nodes and their anonymous volumes, and preserves the dedicated kubeconfig in the run directory. A new container with a reused name fails the ownership check.

## 준비 확인 · Readiness

```bash
kubectl --context "kind-$lab" version
helm version --short
kubectl wait --for=condition=Ready node --all --timeout=120s
kubectl get nodes
kubectl -n kube-system rollout status daemonset/kube-proxy --timeout=120s
kubectl -n kube-system rollout status deployment/coredns --timeout=120s
```

같은 셸에서 장별 예제로 이동한다. Continue with the chapter README in this shell. If systemd or kube-proxy reports “too many open files” on WSL 2, inspect the Docker host’s inotify limits. See the [kind troubleshooting guide](https://kind.sigs.k8s.io/docs/user/known-issues/#pod-errors-due-to-too-many-open-files) and the [WSL 2 run](../test-results/reader/ch11.md#intel-wsl-2에서-관찰한-결과).

## 정리 · Cleanup

장별 실습과 로그 보존을 마친 다음 실행한다. After the chapter’s own cleanup, export cluster logs and delete the dedicated cluster.

```bash
logs=$(mktemp -d "$preface_dir/logs.XXXXXXXX")
kind export logs "$logs" --name "$lab" 2> "$logs/export.err"
```

실패하면 `export.err`와 노드별 파일을 확인하고 새 디렉터리에 다시 수집한다. Review the error and the saved node logs. Repeat the block to keep both attempts. When ready to remove the cluster, run the cleanup separately.

```bash
bash examples/ch01-kind/cleanup.sh "$preface_dir"
```

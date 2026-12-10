# 1장 단일 노드 kind 클러스터 실행 기록

편집 이력: 실행 당시 1장이었던 이 절은 현재 [부록 「로컬 실습 환경 준비」](../../docs/kind.md)에 수록한다. 새 1장의 [Fluss 배포 실행 기록](../first-deployment/2026-12-08-kind-colima.md)은 별도 문서에 있다.

2026-12-08 KST · macOS/Colima 실습 실행 · 저자 리뷰 대기

## 환경

| 항목 | 실행값 |
|---|---|
| 호스트 | macOS 27.0.1, Apple Silicon arm64 |
| Docker | macOS CLI → `colima` 컨텍스트 → Docker Engine 28.4.0, linux/arm64 |
| Colima | 0.10.3, 기본 프로필 CPU 4개·메모리 8GiB 할당. Docker 서버가 보고한 메모리 8309272576바이트 |
| kind / kubectl | kind v0.33.0, kubectl v1.36.4 darwin/arm64 |
| Kubernetes 노드 | `kindest/node:v1.36.4@sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed` |
| 노드 배치 | [작은 환경](../../examples/kind/small.yaml), control-plane 1개 |
| 실행 격리 | 실행별로 고유 클러스터 이름과 별도 kubeconfig를 사용했다. 기본 kubeconfig를 시험에 쓰지 않았다. |

해당 노드 이미지는 시작 전 Colima에 이미 있었다. kind와 kubectl은 공식 릴리스 바이너리의 SHA-256을 확인해 임시 경로에서 실행했다. 첫 다운로드 시간과 Windows/WSL 2에서의 실행은 측정하지 않았다. [kind v0.33.0 릴리스](https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0)

## 첫 실행과 관찰

첫 클러스터 이름은 `fluss-ch01-20261208110521-99113`이었다. `$lab`은 이 이름, `$KUBECONFIG`는 해당 실행에만 쓸 경로, `$node_image`는 환경 표의 전체 이미지 참조다. 적용한 입력은 다음과 같다.

```sh
export DOCKER_CONTEXT=colima KIND_EXPERIMENTAL_PROVIDER=docker
kind create cluster --name "$lab" --config examples/kind/small.yaml \
  --kubeconfig "$KUBECONFIG" --image "$node_image" --wait 180s
kubectl --context "kind-$lab" wait --for=condition=Ready node --all --timeout=120s
kubectl --context "kind-$lab" get nodes
kubectl --context "kind-$lab" get storageclass
kubectl --context "kind-$lab" get statefulsets -A
docker port "$lab-control-plane" 6443/tcp
```

kind가 보고한 control-plane 준비 대기는 17초였다. 이는 이미지 다운로드부터 시작한 전체 실행 시간이 아니다. `get nodes`와 요청별 실제 출력은 아래와 같다.

```output
NAME                                            STATUS   ROLES           AGE   VERSION
fluss-ch01-20261208110521-99113-control-plane   Ready    control-plane   32s   v1.36.4
```

| 추가 조회 | 관찰값 |
|---|---|
| node.status.allocatable | CPU 4, 메모리 8114524Ki |
| node.status.nodeInfo.architecture | arm64 |
| StorageClass | standard (default), provisioner rancher.io/local-path, reclaimPolicy Delete, volumeBindingMode WaitForFirstConsumer, allowVolumeExpansion false |
| 모든 네임스페이스의 StatefulSet | `No resources found` |
| API 서버 `/readyz` | `ok` |
| Docker의 API 포트 게시 | `127.0.0.1:61426` |

Fluss, ZooKeeper, PVC는 배포하지 않았다. 위 결과는 API 서버에 접속할 수 있고 control-plane 노드가 Ready이며 기본 StorageClass를 조회할 수 있는 초기 상태를 설명한다. 동적 포트, 노드 이름과 AGE는 실행마다 달라질 수 있다.

클러스터 생성 프로세스가 아직 끝나지 않은 시점에 병행한 첫 관찰은 `context "kind-fluss-ch01-20261208110521-99113" does not exist`로 실패했다. 생성 명령의 성공 종료 뒤 동일한 kubeconfig로 관찰을 다시 실행해 위 결과를 얻었다.

첫 실행은 `kind delete cluster --name "$lab" --kubeconfig "$KUBECONFIG"`로 정리했다. `docker ps -a`에서 해당 클러스터 라벨의 컨테이너가 0개였고 기존 Docker 네트워크 `kind`는 남아 있었다.

## 장 전용 정리와 고정 이미지 재검증

| 실행 이름 | 이미지 선택 | 결과 |
|---|---|---|
| `fluss-ch01-20261208110653-99749` | 첫 실행과 같은 `--image` | 노드 Ready 확인, 장 전용 정리 성공, 노드 목록 파일 보존 |
| `fluss-ch01-20261208110739-341` | `small.yaml`의 고정 이미지 | 노드 Ready 확인, StatefulSet 0개, 장 전용 정리 성공, 노드 목록 파일 보존 |

세 번째 실행에서는 본문의 설정 파일만 전달했다. `run_dir`의 마지막 디렉터리 이름은 `$lab`과 같고, 내부의 `docker-context` 파일에 시작 시 `docker context show`의 결과를 저장했다.

```sh
kind create cluster --name "$lab" --config examples/kind/small.yaml \
  --kubeconfig "$run_dir/kubeconfig" --wait 180s
kubectl --kubeconfig "$run_dir/kubeconfig" --context "kind-$lab" \
  wait --for=condition=Ready node --all --timeout=120s
bash examples/ch01-kind/cleanup.sh "$run_dir"
kind get clusters
```

세 번째 실행에서 kind가 보고한 노드 준비 대기는 18초였다. 정리 후 `kind get clusters`는 `No kind clusters found.`를 출력했다. 해당 클러스터 라벨을 가진 노드 컨테이너는 0개였고, 노드 목록 파일과 내보낸 로그 파일은 실행 기록 디렉터리에 남았다. 부가 점검에서 정리 직후 삭제된 컨텍스트를 조회하자 `cannot locate context`가 표시됐다. 접속 주소와 노드 상세 정보는 정리 전에 확인해야 한다.

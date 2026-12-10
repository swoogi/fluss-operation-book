# 1·5·9장 설치 전 점검 교정 기록

2026-12-10 macOS arm64에서 차트가 생성하는 주소, 설치기에 전달되는 이미지 이름, 세 워커에 이미지를 준비하는 명령을 확인했다.

## 1장 클러스터 DNS 도메인

Helm 3.18.6으로 [공식 차트 1.0.0](https://downloads.apache.org/fluss/helm-chart/1.0.0/fluss-1.0.0.tgz)을 새로 받았다. 내려받은 패키지의 SHA-256은 `5a4564881913819a341150fe014cd9aaa9996c42e00a50bd7b5d32f7a440b7ce`였다. 실제 kind 클러스터에서 실습용 ZooKeeper Pod의 검색 목록을 다음처럼 읽었다. 이 경로는 Fluss 서버를 설치하기 전에도 ZooKeeper Pod가 준비되면 사용할 수 있다.

```console
$ kubectl -n fluss-remote exec deploy/zk-zookeeper -- cat /etc/resolv.conf
search fluss-remote.svc.cluster.local svc.cluster.local cluster.local
nameserver 10.96.0.10
options ndots:5
```

같은 패키지와 [1장 값](../examples/helm/values-small.yaml)을 사용해 `fluss-first` 네임스페이스로 렌더링했다. 다음은 ZooKeeper 주소와 두 StatefulSet의 시작 명령에서 추출한 값이다. `${POD_NAME}`과 `${POD_NAMESPACE}`는 Pod 안에서 치환된다.

| 조건 | ZooKeeper | CoordinatorServer·TabletServer의 CLIENT 주소 끝부분 |
|---|---|---|
| 기본 차트 | `zk-zookeeper.fluss-first.svc.cluster.local:2181` | 두 주소 모두 `.svc.cluster.local:9124` |
| 후처리기, 도메인 `lab.example` | `zk-zookeeper.fluss-first.svc.lab.example:2181` | 두 주소 모두 `.svc.lab.example:9124` |
| 같은 후처리기, 별도 ZooKeeper 주소 지정 | 지정한 `zk-zookeeper.shared.svc.cluster.local:2181` 유지 | 두 주소 모두 `.svc.lab.example:9124` |

`invalid/domain`을 도메인으로 넘겼을 때 후처리기가 실패했고 Helm도 0이 아닌 상태로 종료했다. 비기본 도메인에 대해서는 렌더링을 검증했다. 해당 도메인을 쓰는 Kubernetes에서의 서버 기동과 SQL 읽기·쓰기는 이번 검사의 범위 밖이다.

## 5장 SQL 클라이언트 이미지 전달

1장에서 사용하는 셸 변수 `client_image`에 예시 레지스트리 주소를 넣고, 5장의 명령으로 `CLIENT_IMAGE`를 export했다. 설치기와 같은 별도의 Bash 프로세스에서 세 신원의 매니페스트를 차례로 `kubectl set image --local`에 전달했다. 결과 JSON에서 세 컨테이너의 이미지가 모두 내보낸 주소와 일치했다.

```text
client-admin    registry.example.org/books/flink-sql:2.3.0-fluss-1.0.0
client-reader   registry.example.org/books/flink-sql:2.3.0-fluss-1.0.0
client-invalid  registry.example.org/books/flink-sql:2.3.0-fluss-1.0.0
```

이 검사는 레지스트리에 접속하지 않고 설치 인수 전달만 확인한다. 실제 클러스터에서 수행한 ACL 시험은 [기존 5장 기록](client-access/2026-12-08-kind-colima.md)에 있다.

## 9장 새 kind의 이미지 준비

9장 원고와 [실습 안내](../examples/rolling-maintenance/README.md)에서 이미지 준비 블록을 추출해 8장 원고의 해당 블록과 동일함을 검사했다. 컨텍스트와 실행 기록 디렉터리는 직전 블록에서 정하고, 클러스터 이름·노드 플랫폼·Dockerfile 경로·SQL 이미지 변수는 적재 블록 안에서 정한다. Helm 설치 명령은 적재를 마친 다음 블록에 있다. 수정한 1·5·9장 원고 및 세 README에 있는 Bash 블록 59개는 모두 `bash -n`을 통과했다.

동일한 이미지 준비 블록을 실행한 [세 워커 적재 기록](scale-rebalance/2026-12-10-kind-install/loaded-images.txt)에는 제어면과 워커 세 대 각각에서 Fluss 1.0.0, ZooKeeper 3.9.2, Flink SQL 클라이언트 이미지를 확인한 결과가 있다. 9장의 전체 서버 교체 결과는 [기존 kind 기록](rolling-maintenance/2026-12-09-kind-reader.md)을 따른다.

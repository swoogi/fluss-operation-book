# 6·7·11장 WSL 2 교정 검증

2026-12-10, Ubuntu 26.04.1 LTS amd64, WSL 2 커널 `6.18.33.2-microsoft-standard-WSL2`. Docker Engine 29.8.2(API 1.56), Buildx 0.37.1, kind 0.33.0, Kubernetes·kubectl 1.36.4, Helm 3.18.6, Python 3.14.4를 사용했다. 실습 중 `fs.inotify.max_user_instances`를 `128`에서 `512`로 임시 조정했다.

## 6·7장 SQL 클라이언트 이미지 적재

수정 전 `docker save --platform linux/arm64`는 amd64로 빌드한 이미지에 해당 플랫폼이 없어 실패했다. 수정한 [6장](../examples/steady-state/README.md#kind에-sql-클라이언트-이미지-적재)과 [7장](../examples/config-change/README.md#kind에-sql-클라이언트-이미지-적재)의 명령은 컨텍스트의 노드에서 `amd64`를 읽고 `linux/amd64` 이미지를 저장했다. 두 적재 명령 뒤 노드의 `crictl images`에서 `docker.io/fluss-ops/flink-sql:2.3.0-fluss-1.0.0`과 이미지 ID `3e82c7881f122`를 확인했다. 첫 확인에서는 검증용 `crictl inspecti` 호출에서 옵션 위치가 잘못돼 재실행했다. 예제의 적재 명령은 그 확인에 앞서 종료 코드 0을 반환했다. 이번 두 장의 검증 범위는 이미지 적재다.

## 11장 세그먼트 배치 판정

수정 전 WSL 2 실행에서 원격 시작 offset은 `0·2·10·20`, 로컬 시작 offset은 `30`이었다. 정상 업로드가 끝난 뒤에도 원격 시작점이 `0·10·20`과 정확히 일치해야 한다는 조건 때문에 대기가 실패했다.

수정한 `wait-layout.sh`를 실행하고 Kubernetes 조회에 표본 응답을 공급했다. 기존 Colima 배치와 위 WSL 2 배치, 로컬 경계를 `34`로 바꾼 배치는 첫 조회에서 통과했다. 원격 세그먼트 없음, 원격 offset 0 없음, 로컬 세그먼트 없음, 로컬 세그먼트 두 개, 원격·로컬 시작점 중복, 로컬 시작점보다 뒤의 원격 시작점은 각각 첫 조회에서 대기했다. 다음 조회에서 정상 배치를 반환하자 통과했다.

같은 날 새 단일 노드 kind에서 [11장 예제](../examples/remote-diagnosis/README.md)를 처음부터 실행했다. 공식 Fluss 차트와 서버 1.0.0, ZooKeeper 3.9.2, RustFS 1.0.0-beta.12, rc v0.1.36을 사용했다. Flink SQL 이미지는 저장소의 Dockerfile로 빌드했다. 이번에는 원격 시작 offset `0·10·20`과 로컬 시작 offset `30`이 관찰됐다. 기준 SQL은 40행을 반환했고, 로컬 경계 시각은 `1796895014212` epoch 밀리초였다. 판정기는 독립 reader Pod 7개의 결과를 대조했다.

| 단계 | 과거 구간 | 최근 구간 |
|---|---|---|
| 정상 | 30행 | 10행 |
| 데이터 경로 차단 | 원격 다운로드 오류, 0행 | 10행 |
| 복구 | 30행 | 10행 |

차단 중에도 관리용 Service에서 `fluss/` 버킷을 확인했다. 데이터용 Service의 준비 주소는 차단 중 0개, 복구 후 1개였다. 서버 로그와 SQL 출력을 보존한 뒤 `cleanup.sh`로 네임스페이스를 정리하고 전용 kind를 삭제했다. inotify 인스턴스 한도는 `128`로 복원했다.

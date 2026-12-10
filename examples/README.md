# 실습 준비 자료

부록의 단일 노드 예제는 macOS·Colima에서 실행했다. 저장소 루트에서 아래 명령을 사용한다.

| 파일 | 사용 시점 |
|---|---|
| [Kubernetes에 첫 Fluss 배포](first-deployment/README.md) | 1장의 ZooKeeper·Fluss 배포, 서버 등록, SQL 입력과 유한 조회 |
| [작은 kind 환경](kind/small.yaml) | 첫 설치와 기본 SQL 확인 후보 |
| [다중 워커 kind 환경](kind/multi-worker.yaml) | 4장에서 여러 워커의 Pod·버킷 복제본 위치를 대조할 로컬 클러스터 구성 |
| [작은 환경의 Helm 값](helm/values-small.yaml) | 공식 차트에서 TabletServer 수와 기본 복제 계수를 함께 줄이는 실습 전용 설정 |
| [TabletServer의 로컬 데이터와 PVC](tablet-pvc/README.md) | 2장의 Pod 교체 전후 PVC·PV, 로그 세그먼트와 SQL 행 대조 |
| [RustFS 원격 저장소 구성](rustfs/README.md) | 원격 객체와 Fluss 과거 읽기를 확인하는 3장 |
| [서버와 버킷 복제본 배치](worker-placement/README.md) | 4장의 워커·Pod·TabletServer ID와 버킷 할당 대조 |
| [클라이언트 접속과 접근 권한](client-access/README.md) | 5장의 접속, 사용자 인증, 테이블 권한 확인 |
| [정상 상태의 기준 기록](steady-state/README.md) | 6장의 입력 전후 Fluss 메트릭과 새 SQL 세션에서 읽은 이벤트 대조 |
| [실행 중인 클러스터 설정 변경](config-change/README.md) | 7장의 변경 전후 적용값과 데이터 대조 |
| [TabletServer 증설과 버킷 재배치](scale-rebalance/README.md) | 8장의 서버 등록 직후와 리밸런싱 완료 후 배치 대조 |
| [TabletServer 롤링 유지보수](rolling-maintenance/README.md) | 9장의 서버별 교체와 다음 교체 전 복제 상태 확인 |
| [워커 중단과 복구](worker-outage/README.md) | 10장의 워커 중단 전후 리더·ISR, 쓰기 응답과 실제 조회 결과 대조 |
| [원격 저장소 접근 장애 진단](remote-diagnosis/README.md) | 11장. 동일 버킷의 최신 읽기와 과거 읽기를 분리해 실패 경로를 좁히고 복구 후 같은 구간 재조회 |
| [TabletServer 볼륨 손실과 복제본 복구](volume-recovery/README.md) | 12장. 남아 있는 복제본과 새 볼륨의 식별자, 리더·ISR 복귀 및 데이터 보존 확인 |
| [용량 압박의 징후와 대응](capacity-pressure/README.md) | 13장. 입력 전후 서버별 데이터 증가량과 파일시스템 여유를 구분하고 조치 효과 확인 |

### 차트 배포 내용 미리 보기

Helm과 네트워크가 있으면 클러스터에 접속하기 전에 리소스를 렌더링할 수 있다. StatefulSet의 replica 수와 서버 ConfigMap의 기본 복제 계수를 대조한다.

```sh
helm template fluss fluss --version 1.0.0 \
  --repo https://downloads.apache.org/fluss/helm-chart \
  --namespace fluss-lab -f examples/helm/values-small.yaml
```

### kind 환경 준비

[부록 「로컬 실습 환경 준비」](../docs/kind.md)의 순서대로 실행한다. 고정한 노드 이미지는 Kubernetes 1.36.4다. 클러스터를 만든 뒤 해당 컨텍스트의 `kubectl version`에서 서버 버전을 읽고, `helm version --short`의 버전이 [Helm 공식 지원표](https://helm.sh/docs/v3/topics/version_skew/)에서 이 서버를 지원하는지 확인한다. 1.36.x는 Helm 3.21.x와 3.22.x의 범위에 들며, [8장 재실습](../test-results/scale-rebalance/2026-12-10-kind-paste.md)에서는 3.22.2를 사용했다. 이름과 kubeconfig는 실행별로 분리한다. 노드와 스토리지 클래스를 관찰하고 로그를 보존한 뒤 [장 전용 정리 스크립트](ch01-kind/cleanup.sh)에 실행 기록 디렉터리를 전달한다. [macOS 실행 기록](../test-results/ch01/2026-12-08-kind-small.md)

Fluss 실제 배포에는 ZooKeeper가 별도로 필요하다. 공식 차트 기본 주소는 같은 네임스페이스의 `zk-zookeeper` Service를 가리킨다. 다른 이름을 쓰면 `configurationOverrides.zookeeper.address`를 실제 주소로 지정한다. PVC와 원격 저장소의 자격 증명과 리소스 요구량은 각 예제의 시작 조건을 참조한다. 다중 워커 환경은 동일 호스트의 자원을 공유한다.

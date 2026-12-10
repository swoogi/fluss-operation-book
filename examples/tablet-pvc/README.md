# TabletServer의 로컬 데이터를 PVC에 보존하기

전용 네임스페이스에서 TabletServer에 1Gi PVC를 연결한다. 같은 StatefulSet의 Pod를 교체하고 Pod·PVC·PV의 UID, 마운트 아래의 로그 파일, 새 SQL 세션의 조회 결과를 전후로 비교한다. 작은 환경에 서버와 테이블 복제본이 각각 하나이므로 교체 중에는 해당 서버를 사용하는 요청이 영향을 받을 수 있다.

## 설치 전에 PVC 요청량 계산하기

다음 계산은 2.2절의 가정을 사용하며 클러스터 접속 없이 Bash에서 실행할 수 있다. 실제 서비스에서는 평소·피크에 대표 데이터를 쓸 때 복제본 한 개를 맡은 파일시스템의 가용 공간 감소량을 기록한다. 아래 Bash 산술식은 용량(GiB), 시간당 증가량(GiB/h), 시간(h)을 정수로 입력한다. 소수 값으로 계획할 때에는 같은 식을 스프레드시트에서 계산한 뒤 최종 요청량을 스토리지 제공 단위에 맞춰 올림한다.

```bash
normal_gib_per_hour=2
peak_gib_per_hour=4
normal_hours=5
peak_hours=1
cleanup_delay_hours=2
replicas_on_server=4
recovery_gib=24
reserve_gib=8
one_copy=$((normal_gib_per_hour * normal_hours))
one_copy=$((one_copy + peak_gib_per_hour * (peak_hours + cleanup_delay_hours)))
volume_gib=$((one_copy * replicas_on_server + recovery_gib + reserve_gib))
printf '복제본 하나 %sGiB, PVC 하나 %sGiB\n' "$one_copy" "$volume_gib"
```

가정값의 결과는 복제본 하나 22GiB, PVC 하나 120GiB다. 여기서는 같은 입력률을 가진 복제본 네 개가 한 서버에 놓인다. 버킷별 부하가 다르면 서버에 놓일 복제본별로 보관량을 계산해 더한다. 여러 테이블이 같은 PVC를 쓰면 그 테이블의 로컬 데이터도 함께 센다. 운영 후보에서는 이 값 이상을 제공하는 요청 크기(예시 `128Gi`)를 운영용 values의 `tablet.storage.size`에 적고 대상 StorageClass에서 검증한다. 독립 파일시스템은 Pod의 가용 공간을, 할당량 기반 볼륨은 할당량과 실제 사용량을 대조한다. kind 기본 local-path에서는 여러 PVC의 `df`가 같은 파일시스템 여유를 표시할 수 있다. 아래 kind 실습은 한 행과 Pod 교체를 확인하므로 저장소의 `1Gi` 값을 사용한다.

## 시작 조건

1장의 [첫 배포 예제](../first-deployment/README.md)와 같은 Kubernetes 접근 권한, Helm, kubectl, Fluss 커넥터를 포함한 Flink SQL 이미지가 필요하다. 해당 이미지의 준비 방법은 1장과 같다. 로컬 kind 환경에서 이미지를 새 클러스터에 적재하거나 기존 클러스터의 노드가 접근할 레지스트리 주소를 사용한다. 이번 실습에는 동적 PVC를 제공하는 StorageClass와 PV 조회 권한도 필요하다. 같은 Bash 세션에서 운영서 저장소 루트에서 시작한다.

```bash
ctx=$(kubectl config current-context)
kubectl --context "$ctx" cluster-info
kubectl --context "$ctx" get storageclass
```

위 목록에서 이 실습의 RWO(ReadWriteOnce) 요청에 사용할 클래스를 선택한다. 운영 후보에서는 `ALLOWVOLUMEEXPANSION`과 프로비저너를 기록하고, 해당 드라이버가 Pod를 실행한 채 파일시스템을 늘릴 수 있는지 확인한다. 기존 볼륨 확장이 어려우면 [새 TabletServer와 PVC로 복제본을 분산하는 경로](../scale-rebalance/README.md)를 검토한다. 아래의 `standard`는 단일 노드 kind의 선택이다. 삭제 정책이 `Retain`이면 실습 종료 후 볼륨 회수 방법을 스토리지 관리자와 확인한다. 로컬 이미지 태그도 같은 방식으로 환경에 맞는 주소를 지정한다.

```bash
storage_class=standard
client_image=fluss-ops/flink-sql:2.3.0-fluss-1.0.0
ns=fluss-pvc
base=examples/tablet-pvc
first=examples/first-deployment
k() { kubectl --context "$ctx" -n "$ns" "$@"; }
mkdir -p .local
record=$(mktemp -d "$PWD/.local/tablet-pvc.XXXXXXXX")
printf '%s\n' "$ctx" > "$record/kube-context"
kubectl --context "$ctx" create namespace "$ns" \
  -o jsonpath='{.metadata.uid}' > "$record/namespace-uid"
```

네임스페이스 생성이 실패하면 여기서 멈춘다. 빈 실습 네임스페이스에서 새 StatefulSet을 설치한다. 전용 네임스페이스는 정리할 때 삭제한다.

## ZooKeeper 준비

[Helm 값](values-pvc.yaml)은 TabletServer의 `storage.enabled`와 `storage.size`를 설정한다. `values-small.yaml`의 단일 서버·복제 설정과 함께 전달한다. 공식 차트는 StatefulSet의 `volumeClaimTemplates`에 `data` 요청을 만들고, TabletServer 컨테이너의 `/tmp/fluss/data`에 같은 이름의 볼륨을 마운트한다.

```bash
k apply -f "$first/zookeeper.yaml"
k rollout status deployment/zk-zookeeper --timeout=120s
```

2장 본문에서 왔다면 2.3절로 돌아가 Helm을 설치한다. README만 따라갈 때에는 다음 블록을 한 번 실행한다.

## 배포와 연결 확인

```bash
helm install fluss fluss --repo https://downloads.apache.org/fluss/helm-chart \
  --version 1.0.0 --kube-context "$ctx" --namespace "$ns" \
  -f examples/helm/values-small.yaml -f "$base/values-pvc.yaml" \
  --set-string "tablet.storage.storageClass=$storage_class" --wait --timeout 4m
k get sts,pvc,pod
```

`data-tablet-server-0`가 `Bound`이고 `tablet-server`가 `1/1`인지 본다. Pending 상태면 `k describe pvc data-tablet-server-0`와 `k describe pod tablet-server-0`의 이벤트를 읽는다. 클래스 이름, 프로비저너 상태, 노드 배치 조건을 확인한다. `WaitForFirstConsumer` 클래스는 사용할 Pod의 배치와 연계해 볼륨을 준비한다.

## SQL Client 준비

```bash
k set image --local -f "$first/flink-client.yaml" \
  "flink-client=$client_image" -o yaml > "$record/flink-client.yaml"
k apply -f "$record/flink-client.yaml"
k wait --for=condition=Ready pod/flink-client --timeout=120s
sql_file() {
  k exec -i flink-client -- timeout --kill-after=5s 180s \
    /opt/flink/bin/sql-client.sh -f /dev/stdin < "$1"
}
```

## 쓰기와 교체 전 관찰

1장의 SQL 파일로 빈 환경에서 이벤트 한 건을 쓴다. 쓰기 완료 메시지를 확인한 뒤 별도 세션으로 읽는다. `01-write.sql`은 초기화할 때 한 번만 실행한다. 잘못된 중복 실행을 복구하려면 필요한 기록을 보존하고 전용 네임스페이스를 정리한 뒤 첫 단계로 돌아간다.

```bash
set -o pipefail
sql_file "$first/sql/01-write.sql" 2>&1 | tee "$record/write.log"
sql_file "$first/sql/02-read.sql" 2>&1 | tee "$record/before-read.log"
bash "$base/observe-storage.sh" "$ctx" | tee "$record/before.txt"
```

읽기 결과에서 `event_id=1`, `note=first-write`인 행을 확인한다. 관찰 도구는 Pod의 `data` 볼륨에서 claim 이름을 읽고, PVC의 `spec.volumeName`을 따라 PV의 UID와 `spec.claimRef.uid`를 출력한다. Pod 안에서는 방금 생성한 테이블의 로그 세그먼트를 찾는다. 테이블 ID는 실행 결과에 따라 달라지므로 경로에서 ID를 고정하지 않는다.

```bash
log_files() {
  k exec tablet-server-0 -- sh -c \
    'cd /tmp/fluss/data && find . -type f -path "./ops/probe_events-*/log-*/*.log" -print' |
    sort
}
log_files | tee "$record/before-files.txt"
```

`before-files.txt`에 상대 경로가 적어도 하나 있어야 한다. 표에 이벤트 한 건이 보여도 로컬 파일을 확인하지 못했으면 쓰기 완료, 올바른 네임스페이스·마운트·테이블 경로를 먼저 점검한다.

## Pod 하나를 교체한다

이 실습 전용 네임스페이스의 TabletServer Pod 하나를 삭제한다. StatefulSet과 PVC를 남겨 컨트롤러가 같은 순번의 Pod를 다시 만들게 한다. 각 대기는 이전 단계가 성공한 뒤 진행한다.

파일 비교까지 성공하면 같은 블록의 마지막 줄이 새 SQL 세션에서 이벤트를 조회한다. 실패 시 Pod 이벤트와 남은 파일을 확인한다.

```bash
pod=tablet-server-0
probe="$base/observe-storage.sh"
sql="$first/sql"
set -o pipefail
test -s "$record/before-files.txt" &&
  k logs "$pod" > "$record/before-tablet.log" &&
  k delete pod "$pod" --timeout=120s &&
  k wait --for=create pod/"$pod" --timeout=120s &&
  k wait --for=condition=Ready pod/"$pod" --timeout=180s &&
  bash "$probe" "$ctx" | tee "$record/after.txt" &&
  python3 examples/tablet-pvc/check-replacement.py "$record" &&
  log_files | tee "$record/after-files.txt" &&
  test -s "$record/after-files.txt" &&
  diff -u "$record/before-files.txt" "$record/after-files.txt" &&
  sql_file "$sql/02-read.sql" 2>&1 | tee "$record/after-read.log"
```

교체가 확인되려면 같은 이름의 Pod UID가 바뀌어야 한다. 같은 PVC UID와 PV UID가 유지되고 PV의 `claimRef.uid`가 이 PVC를 가리키는지 본다. 이번 단일 노드 실행에서 두 Pod는 같은 노드에 배치됐다. 같은 상대 경로의 로그와 같은 이벤트를 함께 확인한 뒤 결과를 해석한다. 워커 또는 디스크를 잃었을 때의 가용성과 백업 복구는 각각 다른 장애 조건이 필요하다.

## 실습 정리

```bash
pv=$(k get pvc data-tablet-server-0 -o jsonpath='{.spec.volumeName}')
policy=$(kubectl --context "$ctx" get pv "$pv" \
  -o jsonpath='{.spec.persistentVolumeReclaimPolicy}')
bash examples/first-deployment/collect-logs.sh "$ctx" fluss-pvc "$record" \
  coordinator-server-0 tablet-server-0
```

로그 수집에 실패하면 출력에 표시된 디렉터리의 `.err`에서 이유를 확인한다. 필요한 로그를 다시 수집한 뒤, 정리를 결정하면 다음 블록을 실행한다.

```bash
bash "$base/cleanup.sh" "$record"
```

정리 도구는 저장한 컨텍스트와 UID를 확인하고 이 네임스페이스를 삭제한다. PVC 삭제 후 PV와 실제 저장소가 어떻게 회수되는지는 StorageClass 및 프로비저너 정책에 따른다. `Delete`이면 다음과 같이 PV 회수를 기다린다. `Retain`이면 남은 PV를 확인하고 해당 스토리지 운영 절차를 적용한다. 전용 kind 클러스터의 종료는 부록의 절차를 따른다.

```bash
if [ "$policy" = Delete ]; then
  kubectl --context "$ctx" wait --for=delete "pv/$pv" --timeout=180s
else
  kubectl --context "$ctx" get pv "$pv"
fi
```

[실행 기록](../../test-results/tablet-pvc/2026-12-08-kind-colima.md) · [Kubernetes StatefulSet](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/) · [PersistentVolume](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)

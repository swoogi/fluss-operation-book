# TabletServer의 로컬 데이터를 PVC에 보존하기

전용 네임스페이스에서 TabletServer에 1Gi PVC를 연결한다. 같은 StatefulSet의 Pod를 교체하고 Pod·PVC·PV의 UID, 마운트 아래의 로그 파일, 새 SQL 세션의 조회 결과를 전후로 비교한다. 작은 환경에 서버와 테이블 복제본이 각각 하나이므로 교체 중에는 해당 서버를 사용하는 요청이 영향을 받을 수 있다.

## 설치 전에 PVC 요청량 계산하기

2.2절과 같은 조건으로 후보 두 개를 비교한다. 아래 값은 GiB 단위다. 전용 파일시스템 전체 크기가 후보와 같고, 다른 파일과 예약분은 아직 반영하지 않은 예시다. 평소 5시간에는 시간당 2GiB, 피크 1시간과 정리 지연 2시간에는 시간당 4GiB씩 복제본 하나가 늘어난다. 같은 부하의 복제본 네 개를 둔 서버에서 복구가 시작된다.

```bash
one_copy=$((5 * 2 + (1 + 2) * 4))
stored=$((4 * one_copy))
recovery=24
peak_during_recovery=$((4 * 4 / 2))  # 복구 중 피크 30분
projected=$((stored + recovery + peak_during_recovery))
limit_percent=85
for candidate in 128 160; do
  if (( 100 * projected < candidate * limit_percent )); then
    decision=시험후보
  else
    decision=제외
  fi
  printf '예상 사용량 %sGiB / 전체 %sGiB: %s\n' "$projected" "$candidate" "$decision"
done
```

예상 사용량은 두 경우 모두 120GiB다. 128GiB는 기본 차단선을 넘고, 160GiB에서는 차단선 136GiB까지 16GiB가 남는다. 실제 서비스에서는 여러 테이블이 함께 쓰는 공간, 예약분과 피크 입력을 반영해 이 여유가 충분한지 측정한다. 여러 데이터 파일시스템이 있으면 Fluss는 가장 높은 사용률을 본다. 볼륨 할당량도 따로 검사한다. 운영용 values의 `tablet.storage.size`에는 대상 StorageClass에서 시험한 값을 적는다. 아래 kind 실습은 한 행과 Pod 교체를 확인하므로 `1Gi`를 사용한다. [Fluss의 차단·재개 설정](https://github.com/apache/fluss/blob/v1.0.0/fluss-common/src/main/java/org/apache/fluss/config/ConfigOptions.java#L442-L463)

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

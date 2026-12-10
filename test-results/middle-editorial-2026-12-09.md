# 6~9장 기술 교정 검증

검토 기준은 `cdd94f7`이다. 7장은 조회 SQL과 검증기를 변경해 빈 kind 클러스터에서 설정 변경과 원복을 재실행했다. 6·8·9장은 기존 표본의 관찰 범위를 바로잡았다.

## 6장 복제 부족 지표

Fluss 1.0의 `ReplicaManager`는 온라인 복제본을 조사하고, `Replica.isUnderReplicated()`는 로컬 서버가 리더이면서 ISR 수가 복제 계수보다 작은 경우에만 참을 반환한다. 보존된 표본에서 이 서버는 단 하나의 버킷 리더였고, 입력 전후 `underReplicated`는 0, 로컬 끝 위치는 0 → 6이었다. 새 세션에서 601~606을 각각 한 번씩 읽었다. 여러 서버에 적용할 때는 각 버킷의 리더가 어느 서버인지 먼저 확인한다. [온라인 복제본 집계](https://github.com/apache/fluss/blob/v1.0.0/fluss-server/src/main/java/org/apache/fluss/server/replica/ReplicaManager.java#L533-L535) · [리더·ISR 조건](https://github.com/apache/fluss/blob/v1.0.0/fluss-server/src/main/java/org/apache/fluss/server/replica/Replica.java#L2489-L2492) · [기존 실측](steady-state/2026-12-08-kind-colima.md)

## 7장 설정 변경과 원복

12월 9일 macOS Colima의 별도 프로필(3 CPU·5GiB)에 단일 노드 kind `fluss-ops-editorial-ch07-20261209`를 만들었다. Kubernetes·kubectl 1.36.4, kind 0.33.0, Helm 3.18.6으로 Fluss 1.0.0과 Flink SQL 2.3.0을 배포했다. [도구 버전과 이미지 식별값](config-change/2026-12-09-kind-colima/environment.txt)

| 테이블 | 처음 확인한 ID | 생성 시점 | 버킷 수 |
|---|---:|---|---:|
| original_events | 0 | 변경 전 | 1 |
| pending_events | 1 | Helm 배포 후, 서버 교체 전 | 1 |
| changed_events | 2 | CoordinatorServer 교체 후 | 3 |
| restored_events | 3 | Helm 원복과 두 번째 교체 후 | 1 |

09:30:42와 09:30:52 UTC에 원본 테이블 ID는 0이었다. ConfigMap이 1에서 3이 된 뒤에도 서버의 기본값은 1이었다. 09:31:19 UTC에 새 CoordinatorServer는 3을 반환했고 그때 만든 테이블 ID 2는 버킷 세 개를 받았다. [최초 관찰](config-change/2026-12-09-kind-colima/01-before.txt) · [배포 직후](config-change/2026-12-09-kind-colima/02-pending.txt) · [교체 후](config-change/2026-12-09-kind-colima/03-changed.txt)

Helm 원복 직후 ConfigMap은 1이었다. 두 번째 재시작 후 서버의 응답도 1이었고, 이전에 만든 세 테이블의 ID와 버킷 수는 유지됐다. 변경 직후와 원복 직후의 새 SQL 세션에서 각각 `(original_events, 701, before)`, `(original_events, 702, after-change)`, `(changed_events, 703, three-buckets)` 세 행을 읽었다. [원복 직후](config-change/2026-12-09-kind-colima/04-rolled.txt) · [최종 테이블 식별값](config-change/2026-12-09-kind-colima/05-restored.txt) · [변경 후 SQL](config-change/2026-12-09-kind-colima/read-three.log) · [원복 후 SQL](config-change/2026-12-09-kind-colima/read-one.log)

저장소 루트에서 새 결과와 이전 결과를 각각 다시 판정할 수 있다.

```bash
python3 examples/config-change/verify.py \
  test-results/config-change/2026-12-09-kind-colima
python3 examples/config-change/verify.py --legacy-combined \
  test-results/config-change/2026-12-08-kind-quality
```

12월 8일의 두 실행은 합산 조회에 테이블 이름을 남기지 않았다. 기본 모드는 이 로그를 거부한다. `--legacy-combined`에서는 당시 표본에 기록된 테이블 ID·버킷 수를 비교하고 합산 행만 일치한다고 출력한다. 원본을 보존하고 임시 사본에 아래 변경을 하나씩 적용했다. [새 실행 판정](config-change/2026-12-09-kind-colima/verify.txt) · [반례별 종료 코드와 진단](config-change/2026-12-09-kind-colima/negative.txt)

| 임시 사본에 적용한 변경 | 검증기가 멈춘 이유 |
|---|---|
| 마지막 표본의 `original_events` ID만 0 → 888 | 과거 합산 모드와 새 모드 모두 최초 ID와 불일치 |
| `pending_events`의 최초 ID를 기존 테이블 ID 0으로 치환 | 다른 테이블과 ID 중복 |
| 변경 후 또는 원복 후 조회에서 703의 출처만 `original_events`로 치환 | 두 경우 모두 행 수와 ID·내용이 같아도 출처가 다름 |
| 원복 후 SQL 출력의 행 수 요약 제거 | 잘린 조회 결과 |

전용 네임스페이스와 kind 클러스터를 삭제하고 해당 클러스터 레이블의 노드 컨테이너가 0개인 것을 확인했다. [정리 결과](config-change/2026-12-09-kind-colima/cleanup.txt)

## 8장 재배치 표본

기존 두 서버와 새 서버에 대해 같은 테이블 ID의 여섯 버킷 할당·리더·ISR을 대조했다. 12월 8일 재실행 표본에서 서버별 복제본 수는 등록 직후 6·6·0개, 재배치 후 4·5·3개였고, 세 버킷에서 새 서버가 ISR에 합류했다. 재배치 전에 쓴 것은 두 행이며 마지막 새 조회에서 801·802·803을 읽었다. 이 표본에는 버킷별 사전 행 목록이나 전송 바이트가 없다. [배치 표본과 SQL](scale-rebalance/2026-12-08-kind-quality.md)

## 9장 교체 관찰

RPC의 시각은 요청을 시작하기 직전에 기록한다. 12월 8일 서버 2를 교체했을 때 06:14:06 UTC에 시작한 요청은 YELLOW, 클러스터 동기화 복제본 합계 6/9, 활성 리더 3/3을 반환했다. 06:14:14에 시작한 요청에서 GREEN·9/9를 읽었고, 새 UID의 Pod가 Ready=True로 기록된 첫 Kubernetes 조회는 06:14:31이었다. 버킷별 ISR은 교체 전후의 별도 표본에만 있다. 두 상태의 정확한 전환 시각과 순서를 이 RPC·Pod 표본으로 확정할 수 없다. [건강 조회](rolling-maintenance/2026-12-08-kind-quality/during-2.txt) · [새 UID·Ready 조회](rolling-maintenance/2026-12-08-kind-quality/pod-2.txt) · [교체 전후 버킷 대조와 SQL](rolling-maintenance/2026-12-08-kind-quality.md)

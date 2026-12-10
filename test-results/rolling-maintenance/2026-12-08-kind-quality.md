# 9장 품질 교정 후 kind 재실행

2026년 12월 8일 macOS Colima의 별도 프로필에 kind 제어면 하나와 워커 세 대를 새로 만들었다. Docker Engine 29.5.2가 보고한 환경은 arm64, 3 CPU, 6,198,788,096바이트였다. kind 0.33.0, Kubernetes와 kubectl 1.36.4, Helm 3.18.6, Fluss 차트·서버·Flink 커넥터 1.0.0, Flink 2.3.0을 사용했다. 7~9장은 같은 클러스터에서 각각 새 네임스페이스로 시작해 장이 끝날 때 정리했다. [도구·워커·이미지 식별값](2026-12-08-kind-quality/environment.txt)

## 퇴거 직전부터 복귀까지의 연속 관찰

기준 행 900을 읽고 서버·PVC·버킷 표본을 저장했다. 같은 전용 네임스페이스에서 PDB의 `minAvailable`을 2에서 3으로 높이고 실제 중단 허용량이 0이 된 표본을 수집했다. `evict.sh`는 RPC·Eviction 전에 거부했다. 바로 뒤에 실제 서버를 다시 조회하자 세 Pod UID가 모두 같았다. 같은 PDB를 원래 값 2로 돌리고 허용량 1을 확인한 뒤 표본을 새로 읽고 서버 2 → 1 → 0 순으로 퇴거했다. [중단 허용량 0](2026-12-08-kind-quality/pdb-blocked.json) · [Eviction 직전 실제 표본](2026-12-08-kind-quality/rejected-pre.json) · [허용량 1 복귀](2026-12-08-kind-quality/pdb-restored.json) · [거부 결과](2026-12-08-kind-quality/rejected.txt) · [거부 직후 실제 표본](2026-12-08-kind-quality/after-rejected.json)

| 대상 | 기준 GREEN 표본 UTC | 퇴거 요청 UTC | 첫 YELLOW UTC | 복귀 GREEN UTC | 후속 12회 중 YELLOW / GREEN | 전후 Pod UID 앞 8자 |
|---|---|---|---|---|---|---|
| 2 | 06:14:02 | 06:14:06 | 06:14:06 | 06:14:14 | 2 / 10 | 39c084b5 → a41cdec7 |
| 1 | 06:15:24 | 06:15:27 | 06:15:27 | 06:15:38 | 3 / 9 | 2059a30e → 87a2371b |
| 0 | 06:17:09 | 06:17:12 | 06:17:12 | 06:17:30 | 3 / 9 | 65c72e3a → 6f9b4bc0 |

각 시각은 UTC로 기록한 RPC 요청 시작·Eviction 요청 직전 시각이다. 표본 사이에 일어난 리더 변경의 정확한 시각과 클라이언트 중단 시간은 이 측정 범위를 벗어난다. 세 퇴거 모두 응답 코드는 201이었다. 교체 뒤 대상 Pod UID만 바뀌고 같은 워커의 PVC UID와 PV 이름은 유지됐다. 세 버킷 모두 리더가 ISR에 있었고 ISR 세 개를 회복했다. 각 복귀 뒤 901, 902, 903을 한 건씩 썼고 마지막 새 SQL 세션에서 900~903을 각각 한 번씩 읽었다. [서버 2 건강 표본](2026-12-08-kind-quality/during-2.txt) · [서버 1 건강 표본](2026-12-08-kind-quality/during-1.txt) · [서버 0 건강 표본](2026-12-08-kind-quality/during-0.txt) · [마지막 SQL](2026-12-08-kind-quality/read-903.txt)

```bash
out=test-results/rolling-maintenance/2026-12-08-kind-quality
for target in 2 1 0; do
  python3 examples/rolling-maintenance/check.py \
    "$out/after-$target.json" "$target" --previous "$out/pre-$target.json"
  id=$((903-target))
  python3 examples/rolling-maintenance/verify-read.py "$out/read-$id.txt" "$id"
done
```

세 장의 네임스페이스와 PV가 남지 않은 것을 확인하고 전용 kind를 삭제했다. 클러스터 레이블을 가진 잔여 노드 컨테이너는 0개였다. [네임스페이스 정리](2026-12-08-kind-quality/cleanup.txt) · [클러스터 정리](2026-12-08-kind-quality/cluster-cleanup.txt)

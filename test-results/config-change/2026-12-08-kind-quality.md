# 7장 품질 교정 후 kind 재실행

2026년 12월 8일 macOS Colima의 별도 프로필에 kind 제어면 하나와 워커 세 대를 새로 만들었다. Docker Engine 29.5.2가 보고한 환경은 arm64, 3 CPU, 6,198,788,096바이트였다. kind 0.33.0, Kubernetes와 kubectl 1.36.4, Helm 3.18.6, Fluss 차트·서버·Flink 커넥터 1.0.0, Flink 2.3.0을 사용했다. 7~9장은 같은 클러스터에서 각각 새 네임스페이스로 시작해 장이 끝날 때 정리했다. [도구·워커·이미지 식별값](2026-12-08-kind-quality/environment.txt)

## 설정 변경 대상과 원복

전용 네임스페이스를 배포하고 기준 행 701을 읽은 뒤 별도 실행 기록에 다른 UID를 넣어 `change.sh stage-three`를 호출했다. 종료 코드가 0이 아니었고 바로 뒤의 Helm 이력에는 최초 리비전 1만 있었다. 실제 실행 기록으로 다시 호출하자 리비전 2에서 값이 3이 됐다. [UID 불일치 거부](2026-12-08-kind-quality/uid-refused.txt) · [거부 후 Helm 리비전](2026-12-08-kind-quality/uid-test-history.json)

ConfigMap은 다섯 단계에서 **1 → 3 → 3 → 1 → 1**이었다. CoordinatorServer 응답은 시작 1, Helm 변경 직후 1, 첫 재시작 후 3, 원복·재시작 후 1이었다. 해당 네 시점에 만든 테이블의 버킷 수는 차례로 1·1·3·1이었다. TabletServer의 UID·컨테이너 시작 시각·재시작 횟수는 유지됐다. 두 번의 CoordinatorServer 재시작 후 새 세션 두 곳에서 각각 701·702·703을 한 번씩 읽었다. [재시작 전 표본](2026-12-08-kind-quality/02-pending.txt) · [원복 후 표본](2026-12-08-kind-quality/05-restored.txt) · [마지막 조회](2026-12-08-kind-quality/read-one.log)

저장소 루트에서 당시 검증을 되풀이한다.

```bash
python3 examples/config-change/verify.py --legacy-combined \
  test-results/config-change/2026-12-08-kind-quality
```

[검증 결과](2026-12-08-kind-quality/verify.txt) · [리비전 1~3](2026-12-08-kind-quality/history.txt) · [네임스페이스 정리](2026-12-08-kind-quality/cleanup.txt)

당시 SQL 출력에는 출처 테이블 열이 없다. 위 명령은 표본의 테이블 ID 유지와 합산 행을 대조한다. 테이블별 행은 [출처를 기록한 재실행](../middle-editorial-2026-12-09.md)에서 확인할 수 있다.

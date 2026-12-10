# 8장 품질 교정 후 kind 재실행

2026년 12월 8일 macOS Colima의 별도 프로필에 kind 제어면 하나와 워커 세 대를 새로 만들었다. Docker Engine 29.5.2가 보고한 환경은 arm64, 3 CPU, 6,198,788,096바이트였다. kind 0.33.0, Kubernetes와 kubectl 1.36.4, Helm 3.18.6, Fluss 차트·서버·Flink 커넥터 1.0.0, Flink 2.3.0을 사용했다. 7~9장은 같은 클러스터에서 각각 새 네임스페이스로 시작해 장이 끝날 때 정리했다. [도구·워커·이미지 식별값](2026-12-08-kind-quality/environment.txt)

## 재배치 요청과 완료 행

서버를 두 대에서 세 대로 늘리고 등록 직후 기존 버킷의 배치를 저장했다. 전용 클러스터의 재배치가 반환한 ID는 `2a28e80a-e30c-4c9b-8b29-fe6559aa8fab`였다. 다른 ID를 `wait-status`에 넣으면 최초 요청의 ID와 다르다는 진단으로 종료했다. 같은 잘못된 ID를 단건 `status`에 넣어 실제 Fluss 응답도 확인했다. 이 클러스터에서는 `NoRebalanceInProgressException`에 요청 ID와 현재 ID가 함께 나왔고, 명령은 실패했다. 올바른 ID를 넣은 `wait-status`는 같은 ID의 `COMPLETED`를 확인하고 종료했다. [제출](2026-12-08-kind-quality/rebalance.txt) · [ID 불일치](2026-12-08-kind-quality/wrong-id.txt) · [다른 ID로 조회한 서버 오류](2026-12-08-kind-quality/unknown-id-sql.txt) · [완료 행](2026-12-08-kind-quality/status.txt)

재배치 이력이 전혀 없는 새 배포에도 접속했다. 9장 전용 네임스페이스에 설치한 직후, 테이블을 만들거나 퇴거를 요청하기 전에 같은 SQL 이미지를 사용했다. `list_rebalance()`와 존재하지 않는 ID를 준 호출은 모두 `Empty set`을 반환했다. 이 출력을 검사기에 다시 넣자 상태 행이 없다는 진단으로 종료했다. [작업 없는 배포의 전체 조회](2026-12-08-kind-quality/no-task-unfiltered.txt) · [작업 없는 배포의 ID 조회](2026-12-08-kind-quality/no-task-with-unknown-id.txt) · [빈 출력 재판정](2026-12-08-kind-quality/empty-status-replay.txt)

| 관찰 시점 | 서버 ID 순서별 복제본 수(실제 리더 수) | 새 세션에서 읽은 ID |
|---|---|---|
| 설치 후 | 6(3) · 6(3) | 801 |
| 서버 등록 직후 | 6(3) · 6(3) · 0(0) | 801, 802 |
| 완료 행 확인 후 | 4(1) · 5(2) · 3(3) | 801, 802, 803 |

세 시점 모두 각 버킷의 복제 계수는 2였고 리더는 해당 ISR에 있었다. 각 조회에서 기대한 ID가 한 번씩 나왔다. [단계별 배치 대조](2026-12-08-kind-quality/check.txt) · [마지막 SQL](2026-12-08-kind-quality/read-after.txt)

5분 동안 완료되지 않는 응답과 실패 상태는 모의 SQL 응답·시계로 검사했다. `REBALANCING`을 반복한 경우 300초에 종료했고, `FAILED`에는 첫 응답에서 종료했다. 이 두 분기의 시간과 응답은 클러스터 실측에서 제외한다. [모의 검사 출력](2026-12-08-kind-quality/poll-fixture.txt)

```bash
python3 examples/scale-rebalance/check.py \
  test-results/scale-rebalance/2026-12-08-kind-quality
```

[네임스페이스 정리](2026-12-08-kind-quality/cleanup.txt)

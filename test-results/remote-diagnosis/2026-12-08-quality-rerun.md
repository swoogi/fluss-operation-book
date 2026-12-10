# 11장 RustFS 경로 장애 재실행

2026년 12월 8일 macOS/Colima arm64에서 빈 단일 노드 kind와 새 기록 디렉터리를 만들었다. 본문 11.1절과 README의 준비 절을 이어서 실행했다. Fluss 배포와 ID 0~39의 쓰기를 한 번 수행한 뒤 독립된 SQL reader 일곱 개로 기준·중단·복구 구간을 비교했다. [도구 버전과 차트 해시](2026-12-08-quality-rerun/versions.txt) · [스토리지 배치](2026-12-08-quality-rerun/storage.txt)

| 시점 | 과거 구간 | 최근 구간 | RustFS 경로 |
|---|---|---|---|
| 정상 | offset 0~29, ID 30개 | offset 30~39, ID 10개 | 로컬 세그먼트 시작 offset 30의 커밋 시각은 UTC 05:59:33.162였다. |
| 데이터 Service 중단 | 시작 offset 10 원격 세그먼트 다운로드 실패 | 기준과 같은 10행 | 관리 Service의 준비 주소와 버킷 목록을 얻었고 데이터 Service의 준비 주소는 0개였다. |
| 복구 | 기준과 같은 30행 | 기준과 같은 10행 | 두 Service가 같은 준비 주소를 반환했고 관리 도구에서 버킷을 다시 조회했다. |

검증기가 실행별 reader UID, 정상 구간의 offset·ID 쌍, 장애 예외와 두 경로 표본을 함께 판정했다. 보존한 결과를 재판정하려면 운영서 루트에서 다음을 실행한다.

```bash
python3 examples/remote-diagnosis/verify.py \
  test-results/remote-diagnosis/2026-12-08-quality-rerun
```

장애 시점 파일을 복구 시점 파일로 바꾼 임시 사본은 SQL 행이 모두 일치해도 종료 코드 1로 거부됐다. 전용 네임스페이스와 kind 노드를 정리했다. [정상 판정](2026-12-08-quality-rerun/check.txt) · [장애 예외](2026-12-08-quality-rerun/incident-history/download-error.txt) · [중단 경로](2026-12-08-quality-rerun/route-incident.txt) · [복구 경로](2026-12-08-quality-rerun/route-restored.txt) · [교체한 표본에 대한 거부](2026-12-08-quality-rerun/route-negative.txt) · [정리 결과](2026-12-08-quality-rerun/cleanup.txt) · [첫 실행 기록](2026-12-08-kind-colima.md)

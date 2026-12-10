# 1~5장 출간 기준 점검과 3·5장 kind 회귀

2026-12-10, macOS arm64·Colima에서 새 단일 노드 kind를 만들었다. kind v0.33.0, Kubernetes와 kubectl v1.36.4, Helm v3.22.2, Docker Server 28.4.0, Fluss 서버·공식 차트 1.0.0, Flink SQL 2.3.0을 사용했다. [도구와 서버 이미지 조회](versions.txt)

[3장 예제](../../../examples/rustfs/README.md)와 [5장 예제](../../../examples/client-access/README.md)는 각각 독립된 네임스페이스에서 배포했다.

## 3장

- 10개씩 네 번 입력했다. `probe_archive-0`의 버킷 0에서 offset 0·10·20의 원격 로그와 offset 30의 로컬 로그를 확인했다. [저장소 목록](storage.txt)
- 첫 `healthy` 조회는 받을 수 없는 이미지로 실행했다. Pod 상태가 `ImagePullBackOff`에 머물렀고, 150초의 준비 대기 뒤 종료 코드 1을 받았다. 실패 기록에 Pod 이름·오류·Pod 상세가 남았으며 성공 결과 파일은 없었다. 원래 이미지로 같은 `healthy` 명령을 다시 실행하자 새 Pod에서 40행을 읽었다. [두 시도의 Pod와 경과](attempts.txt) · [정상 결과 표](healthy.txt)
- `rustfs-data`를 차단한 뒤 첫 조회와 다른 Pod에서 같은 테이블·버킷의 원격 세그먼트 다운로드와 `rustfs-data:9000` 연결 거부를 한 예외에서 확인했다. 준비 주소를 복구한 다음 세 번째 Pod의 40개 offset·이벤트 ID·해시가 모두 정상 조회와 같았다. [다운로드 오류](download-error.txt) · [복구 후 결과 표](recovered.txt)
- 정상 조회의 `ORDER BY` 앞에 `UNION ALL SELECT CAST(0 AS BIGINT), 0, CAST(NULL AS STRING)`을 넣어 같은 Fluss 데이터에서 실제로 41행을 조회했다. 검증기는 NULL 해시가 든 중복행을 거부했다. 정상 실측 표에서 마지막 SQL 완료 행만 제거한 사본도 실패했다. [41행 결과 표](hash-null.txt)

## 5장

- 새 SQL 세션에서 틀린 비밀번호가 거부됐다. 같은 reader의 READ는 부여 전 거부되고 부여 후 `1 / access-check` 한 행을 반환했으며, 회수 뒤 다시 거부됐다. 회수 전후 DESCRIBE는 두 번 모두 `event_id BIGINT`, `note STRING` 순서의 두 행과 같은 종료 건수를 반환했다. [단계별 결과](access-check.txt) · [회수 후 스키마](access/after-describe.log)
- 별도 Fluss 테이블 `schema_probe(event_id BIGINT, note STRING, extra STRING)`을 만들고 같은 reader에 DESCRIBE를 허용했다. 실제로 조회한 3행 표를 원래 회수 후 로그 대신 넣자 검증기는 종료 코드 1을 반환했다. 정상 2행 표에서 SQL 완료 문구를 자른 사본도 종료 코드 1로 거부됐다. [실제 3열 스키마](schema-three.txt) · [거부 결과](access-rejected.txt)

## 정상·실패 표본 다시 판정

저장소 루트에서 실행한다. 검증기는 수집한 자료의 임시 복사본에서 종료 표시를 잘라 보거나 스키마 표본을 교체한다. 마지막 프로세스 종료 코드가 0이면 정상 표본은 모두 통과했고 지정한 실패 표본은 모두 거부된 것이다.

```bash
python3 test-results/publication-final/early/recheck.py
```

이전 5장 실측 자료에서도 같은 판정기를 쓸 수 있도록 2026-12-08의 원래 SQL 로그와 기존 발췌의 헤더·행·종료 문구가 같은지 먼저 확인한 뒤, 원본의 열 구분선과 끝 구분선을 복원했다. [12월 8일 스키마 발췌](../../client-access/2026-12-08-kind-colima/after-describe.log)

## 장별 적용 범위

| 장 | 본문 판단과 근거 | 잘못된 결과·실패 시 대상 보존 |
|---|---|---|
| 1 | 첫 배포에서 한 번 입력하고 새 SQL 세션의 `1 / first-write` 행을 읽는다. | 독자가 실제 행으로 확인한다. 로그 수집과 삭제가 나뉘고 네임스페이스 삭제는 저장 UID를 전제한다. |
| 2 | Pod만 바뀐 경우 이전 PVC·PV·행을 대조한다. 용량 산정과 쓰기 한도는 2·14장 교정에서 함께 다뤘다. | 교체 전·후 UID·바인딩 불일치를 별도 검사한다. 로그 수집과 UID를 확인하는 삭제가 분리돼 있다. |
| 3 | 로컬에서 정리된 세그먼트의 객체와 실제 읽기·복구 결과를 대조했다. | 41행·완료 표시 누락을 거부했고 실패한 reader의 기록을 보존해 같은 단계만 재시도했다. |
| 4 | 3개 버킷 각각의 리더·할당·ISR과 Pod의 서로 다른 워커를 대조한다. | 배치 검사에서 복제본 수·워커 수·ISR·리더를 확인하고 종료 상태를 전달한다. 네임스페이스 삭제 전에 로그를 수집한다. |
| 5 | 로그인 성공과 테이블 읽기를 따로 확인하고 권한을 부여하거나 회수한 뒤 같은 요청을 비교한다. | 허용된 실제 행과 거부 원인, 전체 스키마와 종료 행수를 확인한다. 정리는 해당 네임스페이스 UID에 한정한다. |

1·2·4장의 기존 정상 배포 증적과 실패 대조는 [앞선 kind 검증 기록](../../issue-1-early.md)에 있다.

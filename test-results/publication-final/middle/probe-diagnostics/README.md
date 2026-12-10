# 재배치 관측 장부와 SDK 진단 출력

2026-12-10 · Colima arm64 · Fluss 1.0.0 · 3워커 kind

첫 실행은 서버 증설과 재배치, 관측 프로세스 종료(코드 0)까지 진행됐다. 하지만 호스트에서 `probe verify`는 실패했다. Pod와 호스트에 남은 장부의 SHA-256은 같았다. 1,141행부터 일반 진단 출력이 TSV에 섞였다. `Failed to fetch log from node`와 `NotLeaderOrFollowerException`이 네 번 나타났고 당시 검사기는 숫자 ID를 읽지 못해 예외를 냈다. 별도 SQL 세션은 210행을 돌려줬지만, 이 회차의 지속 관측 전체를 통과로 판정하지 않았다. [변경 전 장부 원본](first-probe.tsv) · [Pod와 호스트 해시](first-sha256.txt) · [프로세스 종료 상태](first-exit-code) · [당시 검증기 오류](first-failure.txt) · [SQL 출력](first-final.txt)

이 진단은 SDK가 버킷별 데이터를 가져오려고 보낸 내부 요청에서 발생했다. 해당 예외를 받으면 Fluss SDK는 낡은 버킷 메타데이터를 무효화해 다음 요청에서 배치를 갱신할 수 있다. 애플리케이션에 반환된 poll 오류, 쓰기 오류·시간 초과는 각 호출의 장부에서 따로 확인한다. [Fluss 1.0의 버킷 단위 오류 처리](https://github.com/apache/fluss/blob/v1.0.0/fluss-client/src/main/java/org/apache/fluss/client/table/scanner/log/LogFetcher.java#L509-L529)

기존 네임스페이스의 로그와 장부를 보존하고 정리한 뒤, 다른 UID의 새 네임스페이스에서 두 서버의 배포부터 다시 시작했다. Java 관측기는 전용 파일을 직접 열고 각 표본을 쓴 뒤 flush한다. 실행 중인 JVM에서 표준 출력(FD 1)과 표준 오류(FD 2)는 `client.log`, 장부(FD 19)는 `events.tsv`를 가리켰다. 호스트로 회수한 이름은 `probe-client.log`와 `probe.tsv`다. [두 네임스페이스 UID](namespaces.txt) · [프로세스의 열린 파일](second-file-descriptors.txt)

기존 정상 기록 208·209·231건은 같은 판독기로 다시 검증했다. 첫 실행의 손상된 장부는 원본 그대로 `verify`와 `report`에 넣었다. 둘 다 같은 1,141행에서 열 수 오류를 알리고 실패했다. [행 대조 거부](first-probe_verify-rejected.txt) · [시간 보고 거부](first-window-rejected.txt)

재실행의 SDK 진단 로그는 675바이트였고 `NotLeaderOrFollowerException`이 세 차례 기록됐다. 같은 시간 동안 애플리케이션의 poll 1,475회 중 208회는 행을 받았고 1,267회는 빈 결과였다. poll 오류와 쓰기 시간 초과는 없었다. 완료 응답을 받은 쓰기 205건은 지속 조회와 새 SQL 세션에서 각각 한 번씩 나왔고 값도 일치했다. 프로세스가 종료 코드 124로 끝난 별도 시험에서는 보관된 부분 표본을 판정기가 거부했다. [SDK 진단 원본](second-client.log) · [요청·행 대조 결과](second-check.txt) · [재실행의 배치·요청 원자료](../../full-kind/ch8/)

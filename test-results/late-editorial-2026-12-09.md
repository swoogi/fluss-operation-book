# 10~13장 교정 검증

2026-12-09, macOS·Colima. 12월 8일의 장별 kind 실행 두 건씩을 수정한 판정기로 다시 읽었다. 오류 대조에는 원본을 복사한 임시 디렉터리를 사용했다.

## 10장 워커 복귀 후 재개

첫 실행의 최종 행은 1001·1003·1006이었고, 다음 실행에서는 1001·1003·1004였다. 수정한 장부 판정 절차에서 두 실행 모두 성공했다. [첫 실행 원자료](worker-outage/2026-12-08-kind-colima/) · [다음 실행 원자료](worker-outage/2026-12-08-quality-kind/)

`exercise.py --finish-restored`의 진입 분기는 두 번째 실행의 장부와 대상 정보를 읽고 상태 조회와 SQL 호출을 기록용 대역으로 바꾸어 검사했다. 1004의 시작 기록이 없는 경우(`write-1004.txt`만 있음), 다른 워커, Ready가 아닌 워커, 빠진 ISR 구성원은 모두 읽기·쓰기 호출 전에 거부됐다. 아래 표의 조회·쓰기 순서는 실제 CLI가 호출한 함수다. 이 분기 대조로 새 SQL 실행이나 워커 중단 시간을 측정하지는 않았다.

| 1004 상태 | 1006 기록 | 재개가 호출한 동작 |
|---|---|---|
| 완료 응답 | 없음 | 최종 조회 |
| 미확정 | 없음 | 선행 조회 → 1006 한 번 쓰기 → 최종 조회 |
| 미확정 | 기존 SQL 출력 또는 1006 시작 장부만 있음 | 최종 조회 |

## 11장 원격 읽기 대상

`python3 examples/remote-diagnosis/verify.py <실행 디렉터리>`로 [첫 실행](remote-diagnosis/2026-12-08-kind-colima/)과 [다음 실행](remote-diagnosis/2026-12-08-quality-rerun/)이 통과했다. 장애 중 예외에 기록된 세그먼트의 시작 offset은 각각 0과 10이었다. 두 경우 모두 예외의 테이블 ID·Fluss 버킷·파일명과 S3 버킷 `fluss`에서 조회한 객체 키가 실행 시점의 목록과 일치했다.

다음 실행의 사본에서 테이블 ID와 객체 경로를 함께 다른 테이블로 바꾸기, Fluss 버킷 번호 바꾸기, 양쪽 offset을 목록에 없는 110으로 바꾸기, 예외 첫 줄의 UUID만 바꾸기, 실패 주소를 관리 주소로 바꾸기, 원격 목록의 시작 표식 제거를 각각 시도했다. 여섯 번 모두 최종 검증기가 종료 코드 1을 반환했다. 3장의 기존 단일 인수 호출도 [실제 오류 출력](rustfs/2026-12-08-quality-rerun/download-error.txt)으로 통과했다.

별도 Colima VM(3 CPU·5GiB)의 새 kind에서 reader Pod 7개를 사용했다. 기준 전체 조회 뒤 정상 상태의 과거·최근 구간은 각각 30행·10행이었다. 중단 중 과거 조회는 다운로드 오류로 0행, 최근 조회는 10행이었고, 복구 후에는 다시 30행·10행이었다. 실패한 파일은 테이블 0·버킷 0의 시작 offset 10 객체였고 저장한 원격 목록에서 같은 키를 확인했다. [SQL·경로 판정](remote-diagnosis/2026-12-09-kind-editorial/check.txt) · [저장소 표본](remote-diagnosis/2026-12-09-kind-editorial/storage.txt) · [reader 예외](remote-diagnosis/2026-12-09-kind-editorial/incident-history/download-error.txt) · [정리 결과](remote-diagnosis/2026-12-09-kind-editorial/cleanup.txt)

## 12장 Pod와 새 볼륨의 연결

`python3 examples/volume-recovery/check.py <실행 디렉터리>`로 [첫 실행](volume-recovery/2026-12-08-kind-colima/)과 [다음 실행](volume-recovery/2026-12-08-quality-kind/)이 통과했다. 다음 실행의 `after.json` 사본에서 교체된 Pod가 다른 PVC를 참조하는 경우, 이전 Pod UID가 남은 경우, Ready가 거짓인 경우, 새 PV의 claimRef UID가 바뀐 경우, 이전 PV 이름이 남은 경우를 각각 검사했다. 다섯 번 모두 종료 코드 1과 `복구 Pod의 data 마운트와 새 PVC·PV의 UID 연결 확인`을 반환했다.

새 전용 kind에서 컨트롤 플레인 한 대와 워커 세 대를 만든 뒤 장의 처음부터 1203 조회·정리까지 다시 실행했다. `wait-state.py after`가 반환한 Ready Pod의 `data` 볼륨은 `data-tablet-server-2`를 참조했다. 이 PVC의 `spec.volumeName`으로 읽은 PV의 claimRef UID도 새 PVC UID와 일치했다. 아래 값은 UID의 첫 여덟 자리다.

| 대상 | 분리 전 | 복구 후 |
|---|---|---|
| Pod UID | `e70f70cc` | `1c22cb32` |
| PVC UID | `97fb9a9f` | `12fa2fb9` |
| PV UID | `30397cff` | `80ef10e9` |
| PV의 claimRef UID | `97fb9a9f` | `12fa2fb9` |

이번에는 분리할 서버 2가 팔로워였다. 버킷 0의 리더는 분리 중에도 0이었다. ISR 수는 분리 전 3개, 분리·회수 중 2개, 복구 후 3개였다. 기동 전 일반 파일은 0개였고, 1202를 쓴 뒤 생존 두 서버에서 조회한 세그먼트와 복구 후 세 서버의 세그먼트 SHA-256이 모두 같았다. 1203을 쓴 뒤 새 SQL 세션은 1201·1202·1203을 한 번씩 반환했다. 실습 네임스페이스와 전용 kind 노드를 모두 정리했다. [실행 전 표본](volume-recovery/2026-12-09-kind/before.json) · [복구 표본](volume-recovery/2026-12-09-kind/after.json) · [판정 출력](volume-recovery/2026-12-09-kind/check.txt) · [SQL·파일·정리 기록](volume-recovery/2026-12-09-kind/)

## 13장 loop 해제 확인

Colima에서 실습과 같은 `kindest/node:v1.36.4` 이미지로 일회용 privileged 컨테이너를 만들었다. 호스트 디렉터리를 바인드하지 않았다. `node-volumes.sh`의 `docker exec`에 전달하는 Bash 블록을 그대로 실행해 컨테이너 고유 경로의 48MiB 일반 파일에 ext4를 만들었다. 이번 실측 범위는 파일시스템 해제 단계다. 두 [기존 kind](capacity-pressure/2026-12-08-kind-colima/) [실행 기록](capacity-pressure/2026-12-08-quality-kind/)의 전체 용량·행 판정도 다시 통과했다.

| 입력 상태와 조작 | 해제 결과 |
|---|---|
| 실제 ext4 마운트와 연결된 loop 장치 | `released /dev/loop0`, 종료 코드 0 |
| 해제 완료 후 같은 명령 재호출 | `no owned mount to release`, 종료 코드 0 |
| 다른 프로세스가 해당 장치 파일만 열어 둔 채 umount 실행 | 조회 기한까지 연결이 남아 종료 코드 1 |
| 같은 파일에 실제 loop를 다시 연결하고 마운트는 하지 않음 | 남은 연결 경고, 종료 코드 1 |
| 새로 마운트한 뒤 umount 직후의 `losetup -j`만 빈 표준출력과 종료 코드 17로 대체 | `loop 연결 조회 실패`, 해제 명령 종료 코드 1 |
| 조회 오류 대체를 제거하고 실제 조회로 다시 실행 | `no owned mount to release`, 종료 코드 0 |

남은 연결을 실험 중 정리할 때는 생성한 파일과 연결된 단일 장치 번호를 대조했다. 마지막에 실험용 컨테이너와 해당 컨테이너의 익명 볼륨을 삭제했다. `cleanup.sh`에서 클러스터 삭제는 모든 노드의 해제 명령이 성공한 다음에만 실행된다. [실행 출력](capacity-pressure/2026-12-09-loop/release.txt)

정리 완료 표식이 있는 임시 디렉터리에서는 Docker가 해당 전용 이름의 컨테이너 0개를 응답한 경우에만 완료 메시지가 나왔다. 존재하지 않는 소켓으로 Docker 조회를 실패시킨 경우에는 1로 종료됐고 완료 메시지는 나오지 않았다.

12장 전용 네임스페이스를 삭제한 뒤 실제 kind 워커에서도 해제 명령을 반복했다. 그 워커의 private mount namespace에서 96MiB tmpfs를 `/var`에 마운트하고 새 48MiB 파일만 사용했다. 정상 해제, 이미 해제된 상태의 재호출, 남은 실제 연결, 해제 직후의 조회 실패와 재시도를 확인했다. 나가기 전 실습 파일의 연결은 0개였고 워커 원래 마운트의 장치·파일시스템은 전후가 같았다. [kind 워커 실측 출력](capacity-pressure/2026-12-09-loop/kind-worker.txt)

마운트 격리를 검증하는 첫 준비 시도에서는 Docker 복사가 워커의 임시 경로를 찾지 못했다. `docker exec` 표준입력으로 스크립트를 전달했다. 격리한 `/var`의 종류는 그 경로에서 `stat -f`로 확인하고 통상 디렉터리 `/var/lib`를 준비했다. 조회 오류를 주입하는 실행 파일도 해당 tmpfs에 두고 실제 종료 코드 17을 확인했다. 이 준비 시도의 결과는 성공한 해제 측정에 포함하지 않았다.

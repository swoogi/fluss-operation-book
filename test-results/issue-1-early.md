# 1~5장 재실습과 실패 판정

2026년 12월 10일, macOS arm64의 Colima Docker Engine 28.4.0(4 CPU, 8 GiB)에 `kind v0.33.0`으로 전용 클러스터를 새로 만들었다. 제어면 하나와 워커 세 대가 Kubernetes v1.36.4로 Ready였다. 각 장은 빈 전용 네임스페이스에서 시작했다. kubectl v1.36.4, Helm v3.22.2, Fluss 차트·서버·커넥터 1.0.0, Flink SQL 2.3.0(Java 17)을 사용했다. 이 실행은 macOS 검증이다.

## 이미지 플랫폼과 클러스터 식별

- arm64 호스트에서 1장과 3장의 Dockerfile을 각각 `docker buildx build --platform linux/amd64 --push`로 빌드했다. 4·5장이 사용하는 SQL 이미지는 1장과 같다. 이 시험만을 위해 연 루프백 레지스트리에서 `imagetools inspect`로 실행 이미지가 모두 `linux/amd64`인지 확인한 뒤 레지스트리를 정리했다. 1장 실행 매니페스트 digest는 `sha256:96305a6a03ee7d579652efc5e05ca5792bf698c1a4c281c63bfea484eecd72cf`, 3장은 `sha256:3b59d56360c31dba55f3d0e2c979d7d45df0773184141f9e3b0e004c93be1419`이었다.
- 실제 arm64 kind에는 같은 Dockerfile로 만든 arm64 태그를 별도로 적재했다. 오류 시험에서는 `kind get kubeconfig`, 두 번의 클러스터 UID 조회, 플랫폼별 Docker 저장을 그대로 실행하고 마지막 적재 호출만 종료 코드 17로 실패시켰다. 이전 `lab`이 없는 셸과 `lab=old-name`을 내보낸 셸 모두 대상은 `fluss-i1-early-20261210`이었고 실패 코드 17과 21,350,400바이트의 전송 파일이 남았다. [실패 경로별 종료 코드](issue-1-early/negative.txt)
- 공식 차트와 각 장의 values로 3·5장 릴리스를 각각 `cluster.local`과 `cluster.test`로 렌더링했다. 네 조합 모두 ZooKeeper 주소 하나와 광고 리스너 두 개가 지정한 도메인을 사용했다. 실제 SQL 실습에서는 kind의 기본 도메인을 사용했다.

## PVC 교체 전후의 독자 명령

1장에서 입력 완료 후 새 SQL 세션에 `1 | first-write` 한 행이 나타났다. 2장은 동일한 한 행을 쓰고 원고 2.5절의 Bash 블록을 추출해 그대로 실행했다.

교체 전 대기 조건의 실패도 별도로 확인했다. 명령 대역에서 Ready 대기 실패, 같은 Pod UID, 빈 이전 파일 목록, 빈 새 파일 목록, 불일치 파일 목록을 각각 넣었다. 다섯 경우에 블록이 모두 실패하고 다음 SQL 호출은 0회였다. 정상 대역만 SQL을 한 번 호출했다.

재실습 도중 기존 Colima 디스크의 높은 점유율로 2장 쓰기가 잠시 지연됐다. SQL 로그에는 `DISK_WRITE_LOCKED`, 사용률 85.14%, 한도 85.00%가 남았고 TabletServer는 80.00% 이하에서 쓰기를 재개한다고 기록했다. 전용 kind에 이 시험이 적재한 중복 이미지를 걷어 내고 디스크 사용률이 내려간 후, 같은 입력이 재시도되어 완료됐다. Fluss 설정은 기본값을 사용했다.

교체 결과 Pod UID는 `3a130a7e…`에서 `9b5bc674…`로 바뀌었다. PVC UID `40396f16…`, PV UID `ae7e19bb…`, PV의 claimRef UID와 비어 있지 않은 세그먼트 목록은 유지됐다. 새 SQL 세션이 `1 | first-write` 한 행을 반환했다.

로그 수집에는 실제 존재하지 않는 `missing-test-pod`와 정상 TabletServer를 함께 지정했다. 명령은 실패를 반환했고 누락 Pod의 `.err`에는 Kubernetes `NotFound`가, 정상 Pod의 `.log`에는 서버 로그가 남았다. 별도 정리 명령을 실행할 때까지 네임스페이스를 계속 조회할 수 있었다. 수집을 재시도하면 새 디렉터리를 사용하여 이전 실패 기록도 유지했다.

실행 기록에서 바인딩만 다시 판정하려면 아래처럼 복사본으로 확인한다. 두 번째 호출에서 이전 Pod UID가 그대로 남은 표본을 거부해야 한다.

```bash
sample=test-results/issue-1-early
tmp=$(mktemp -d)
cp "$sample/pvc-before.txt" "$tmp/before.txt"
cp "$sample/pvc-after.txt" "$tmp/after.txt"
python3 examples/tablet-pvc/check-replacement.py "$tmp"
cp "$tmp/before.txt" "$tmp/after.txt"
python3 examples/tablet-pvc/check-replacement.py "$tmp"
```

## RustFS 원격 읽기 장애

3장에서는 네 번의 입력을 마친 뒤 offset 0을 포함한 원격 객체와 offset 30에서 시작하는 로컬 세그먼트를 확인했다. 새 reader가 읽은 40행의 offset·이벤트 ID·페이로드 해시를 저장했다. 데이터 Service의 Ready 엔드포인트가 0개가 되자 해당 테이블 ID 0, 버킷 0, offset 10에서 시작하는 원격 세그먼트를 내려받는 요청이 `rustfs-data:9000`에서 거절됐다. 같은 원격 키가 장애 전 목록에도 있었다. 엔드포인트 복구 후 다른 새 reader에서 40행의 offset·ID·해시가 정상 시점과 모두 일치했다. [장애 전 저장소 목록](issue-1-early/remote-storage.txt) · [실제 다운로드 오류](issue-1-early/remote-download-error.txt)

아래 두 호출은 같은 저장소 목록을 쓴다. 위에서 수집한 오류는 0을, 테이블을 99·버킷을 6으로 바꾼 로그 사본은 1을 반환했다.

```bash
sample=test-results/issue-1-early
checker=examples/rustfs/verify-offline.py
python3 "$checker" "$sample/remote-download-error.txt" "$sample/remote-storage.txt"
python3 "$checker" "$sample/other-table-download-error.txt" "$sample/remote-storage.txt"
```

## 4장 SQL 로그와 복제본

4.3절의 최초 쓰기를 한 번 실행하고 그 stdout·stderr를 `write.log`에 보존했다. 별도 세션에서 읽은 `101 | worker-check` 한 행이 `read.log`에 남았다. 테이블 ID는 0이었고 세 버킷의 할당은 순서대로 `[1, 0]`, `[0, 2]`, `[2, 1]`이었다. 세 버킷 모두 할당과 ISR이 일치했고 각각 두 워커에 걸쳐 있었다. [배치 원자료](issue-1-early/placement.txt)

## 5장 접속과 접근 권한

`domain=cluster.local`을 지정한 설치기로 배포했다. reader에서 CoordinatorServer의 Service와 TabletServer가 광고한 `tablet-server-0.tablet-server-hs.fluss-access.svc.cluster.local`을 각각 해석했고 두 TCP 9124 연결이 열렸다. 잘못된 비밀번호는 인증 단계에서 거부됐다. 유효한 reader는 처음에 DESCRIBE만 가능했고 READ 추가 후 `1 | access-check` 한 행을 조회했다. READ 회수 후 스키마의 두 열은 계속 보였고 같은 SELECT는 다시 거부됐다. 모든 장에서 로그 수집을 마친 뒤 전용 네임스페이스 정리를 별도 명령으로 실행했다. [DNS·TCP](issue-1-early/access-route.txt) · [인증·ACL 판정](issue-1-early/access-results.txt)

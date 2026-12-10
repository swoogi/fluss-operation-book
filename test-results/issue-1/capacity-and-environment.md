# 13·14장과 부록 재실행

2026년 12월 10일 macOS arm64에서 Colima의 Docker Engine 28.4.0(4 CPU·8GiB), kind v0.33.0, Kubernetes v1.36.4, Helm v3.22.2를 사용했다.

## 13장 이미지 선택과 볼륨 확장

이전 셸의 `CLIENT_IMAGE`에 존재하지 않는 레지스트리 주소를 넣은 뒤 새 세 워커 kind에서 예제의 이미지 준비·배포 명령을 순서대로 실행했다. SQL Client에는 실제로 빌드해 세 워커에 적재한 `fluss-ops/flink-sql:2.3.0-fluss-1.0.0` 태그가 지정됐고 Pod가 Ready가 됐다. 비교한 세 값은 [이미지 선택 기록](capacity/image-selection.txt)에 있다.

버킷 0의 두 복제본에서 로그 길이는 0 → 4,409,416 → 8,811,576바이트로 늘어났다. 확장 대상으로 고른 워커의 가용 공간은 32,037,888바이트에서 62,958,592바이트로 늘었다. 입력을 마친 뒤 확장했고, 나머지 두 파일시스템의 전체 크기와 세 서버의 Pod UID는 유지됐다. 확장 전후 SQL 집계에서 모두 32,768행, 고유 ID 32,768개, ID 범위 1~32,768, payload 불일치 0건을 확인했다. [두 번째 입력 뒤 표본](capacity/batch-2.json) · [확장 후 표본](capacity/grown.json) · [최종 판정](capacity/check.txt)

## 14장에 적용할 저장소 조건

공식 Helm 차트 1.0.0에서 TabletServer의 StatefulSet 템플릿을 각각 기본값과 `--set tablet.storage.enabled=true`로 렌더링했다. 기본값은 이름이 `data`인 `emptyDir` 볼륨을, 활성화한 구성은 이름이 `data`인 `volumeClaimTemplates`를 만들었다.

새 단일 노드 kind에 Ready 상태의 Pod 세 개를 만들고 14장의 동일한 조회 명령을 실행했다. 볼륨 이름은 모두 `data`였다.

| Pod의 실제 구성 | 조회 결과 |
|---|---|
| [emptyDir](capacity/volume-emptydir.txt) | `type=emptyDir`와 워커 이름. PVC·PV 조회 없이 끝났다. |
| [클래스 없는 정적 PV](capacity/volume-static.txt) | `class=<none>`, `LocalVolume`, 해당 노드의 hostname 제약이 표시됐다. |
| [동적 PVC](capacity/volume-dynamic.txt) | `class=standard`, `rancher.io/local-path`, `WaitForFirstConsumer`와 실제 PV 이름이 표시됐다. |

## 부록 로그 내보내기

새 단일 노드에서 kube-proxy와 CoreDNS의 rollout까지 확인했다. 존재하지 않는 Docker 컨텍스트를 선택한 채 수집 블록을 실행하자 종료 코드 1과 오류 파일이 남았다. 원래 컨텍스트에서 다시 조회한 kind 목록에 같은 클러스터가 있었다. 정상 엔진에서 수집 블록을 다시 실행해 별도 디렉터리에 `journal.log`와 `kubelet.log`를 확보했다. 그 뒤 별도 삭제 블록을 실행하자 전용 클러스터가 사라졌다. [실패·재수집과 최종 삭제 출력](capacity/appendix.txt)

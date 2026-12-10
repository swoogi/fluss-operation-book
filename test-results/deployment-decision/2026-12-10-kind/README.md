# 14.3절 데이터 볼륨 조회

2026-12-10, macOS arm64, Colima, Kubernetes 1.36.4 단일 노드 kind. 별도 네임스페이스에 `registry.k8s.io/pause:3.10` Pod 두 개를 만들고 각각 `data`라는 PVC 볼륨을 읽기 전용으로 마운트했다. 두 Pod가 모두 Ready가 된 뒤 원고의 [조회 스크립트](../../../examples/volume-recovery/inspect-replica-volume.sh)를 같은 컨텍스트·네임스페이스에서 각 Pod에 한 번씩 실행했다.

| 구성 | 확인한 출력 |
|---|---|
| 클래스 이름이 빈 정적 local PV, 1Mi, `Retain` | `class=<none>`, `Bound`, `Type: LocalVolume`, `Path: /tmp`. PV의 노드 제약이 Pod가 배치된 워커의 호스트명과 일치했다. [전체 출력](static.txt) |
| `standard` 동적 PVC, 1Mi | `class=standard`, 프로비저너 `rancher.io/local-path`, 바인딩 모드 `WaitForFirstConsumer`. [전체 출력](dynamic.txt) |

클래스 이름이 있을 때와 없을 때 모두 종료 코드 0을 확인했다. 이번 시험은 조회 명령의 분기를 검증했다. 본문의 세 TabletServer 배치표는 [12장 복구 직후의 실측](../../volume-recovery/2026-12-08-quality-kind/topology.txt)이다. 시험 전용 네임스페이스와 정적 PV는 조회 후 정리했다.

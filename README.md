# 쿠버네티스에서 운영하는 Apache Fluss · 실습 예제

[English](README.en.md) · [한국어 장별 실습 안내](examples/README.md) · [대표 실행 기록](test-results/reader/README.md)

한국어판과 영문판에서 함께 사용하는 Helm 값, Kubernetes 매니페스트, SQL, 실습 스크립트와 관찰 기록이다. 아래 명령으로 책에서 사용하는 판본을 받는다. [한국어판 실습 태그](https://github.com/swoogi/fluss-operation-book/tree/labs-2026-12-11-r4)

```bash
git clone --branch labs-2026-12-11-r4 --depth 1 \
  https://github.com/swoogi/fluss-operation-book.git
cd fluss-operation-book
```

macOS에서는 Colima, Windows에서는 WSL 2 Ubuntu의 Bash를 사용한다. 노트북에서 실습할 때에는 [단일 노드 또는 세 워커 kind 환경](docs/kind.md)을 먼저 만들고, 저장소 루트에서 각 장 README의 명령을 실행한다. 10·12·13장은 해당 예제에서 전용 클러스터를 만든다. Kubernetes, Helm 3, Docker Buildx와 Python 3.9 이상을 준비한다. 8장의 연속 읽기·쓰기 측정에는 호스트의 JDK 17 이상이 필요하다.

- [2장 PVC 용량 산정과 Pod 교체](examples/tablet-pvc/README.md)
- [8장 TabletServer 한 대 증설 및 복제본 재배치](examples/scale-rebalance/README.md)
- [11장 원격 데이터 경로 장애·복구](examples/remote-diagnosis/README.md)
- [본문에서 인용한 장별 실행 기록](test-results/reader/README.md)
- Intel WSL 2에서 확인한 [5장 DNS와 권한](test-results/reader/ch05.md#wsl-2에서-확인한-dns와-접근-권한) · [8장 증설과 예열 실패](test-results/reader/ch08.md#wsl-2에서-확인한-증설과-예열-실패) · [6·7장 이미지 적재와 11장 장애 복구](test-results/reader/ch11.md#intel-wsl-2에서-관찰한-결과)

각 장의 정리 명령은 실습 네임스페이스의 데이터를 삭제한다. 정리 전에 필요한 로그와 측정값을 호스트에 보관한다.

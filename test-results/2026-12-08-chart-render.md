# 작은 환경의 Helm 매니페스트 렌더링

2026-12-08 · 정적 렌더링 성공 · 클러스터 실행 상태 `not-tested`

Helm 3.18.6으로 공식 차트 1.0.0과 [작은 환경 설정](../examples/helm/values-small.yaml)을 렌더링했다. 릴리스 이름은 `fluss`, 네임스페이스는 `fluss-lab`이다. 실행 명령은 [예제 안내](../examples/README.md)에 있다.

렌더링 결과에는 리소스 5개가 있었다. StatefulSet 두 개의 `spec.replicas`는 각각 1이고 서버 ConfigMap의 `default.replication.factor`도 1이었다. 이 기록은 YAML과 차트 병합 결과에 대한 것이다. ZooKeeper 연결, 서버 기동, SQL 접근과 데이터 보존은 실습 실행에서 확인한다.

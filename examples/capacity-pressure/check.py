"""Compare four saved snapshots and the bounded SQL reads before and after growth."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sql_result import read_sql_table

out = Path(sys.argv[1])
phases = ["baseline", "batch-1", "batch-2", "grown"]
snaps = [json.loads((out / (p + ".json")).read_text()) for p in phases]


def require(condition, message):
    if not condition:
        sys.exit(message)


by_node = []
for p, snap in zip(phases, snaps):
    require(snap["table_id"] == snaps[0]["table_id"] and
            set(snap["replicas"]) == set(snaps[0]["replicas"]), p + ": 테이블/할당 변경")
    servers = {r["worker"]: r for r in snap["servers"]}
    require(len(servers) == len({r["filesystem"] for r in servers.values()}) == 3,
            p + ": 독립 파일시스템 세 개가 필요합니다")
    require(len(snap["replicas"]) == 2 and set(snap["isr"]) == set(snap["replicas"])
            and snap["leader"] in snap["isr"], p + ": 버킷 상태를 확인하세요")
    require(len([v for v in servers.values() if v["bucket_replica"]]) == 2,
            p + ": 두 워커에 복제본이 있어야 합니다")
    by_node.append(servers)

grown_nodes = [node for node, row in by_node[3].items()
               if row["total_bytes"] > by_node[2][node]["total_bytes"]]
require(len(grown_nodes) == 1, "파일시스템 한 곳의 확장을 확인하세요")
selected = grown_nodes[0]
candidates = [row for row in by_node[2].values() if row["bucket_replica"]]
require(by_node[2][selected]["bucket_replica"] and
        by_node[2][selected]["available_bytes"] == min(row["available_bytes"] for row in candidates),
        "복제본이 있고 가용 공간이 가장 적었던 워커를 확인하세요")
for node in by_node[0]:
    rows = [m[node] for m in by_node]
    a, b, c, d = rows
    for key in ["pod_uid", "pv", "filesystem", "bucket_replica"]:
        require(len({r[key] for r in rows}) == 1, f"{node}: {key} 변경")
    sizes = [r["log_bytes"] for r in rows]
    free = [r["available_bytes"] for r in rows]
    if a["bucket_replica"]:
        require(sizes[0] < sizes[1] < sizes[2] == sizes[3],
                f"{node}: 할당된 버킷 로그의 두 차례 증가 확인")
        require(free[0] > free[1] > free[2], f"{node}: 입력 후 가용 공간 감소 확인")
    else:
        require(sizes == [0, 0, 0, 0], f"{node}: 할당되지 않은 버킷의 파일 확인")
    if node == selected:
        require(free[3] > free[2] and d["total_bytes"] > c["total_bytes"],
                f"{node}: 확장 후 df 변화 확인")
    else:
        require(d["total_bytes"] == c["total_bytes"], f"{node}: 제어 워커 용량 변경")
    print(node, "log_bytes", *sizes, "available_bytes", *free)

for phase in ["before", "after"]:
    rows = read_sql_table(out / f"read-{phase}.txt",
                          ("rows_seen", "unique_ids", "first_id", "last_id", "bad_payloads"))
    require(rows == [("32768", "32768", "1", "32768", "0")],
            phase + ": 예상 집계 결과 한 행이 필요합니다")
print("grew", selected, "all 32768 IDs and payloads matched before and after")

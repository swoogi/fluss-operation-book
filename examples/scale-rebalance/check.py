"""Compare three placement snapshots from the same Fluss table."""
import argparse
import json
from collections import Counter
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", type=Path, help="placement-*.json의 경로")
parser.add_argument("through", nargs="?", default="after",
                    choices=["before", "registered", "after"])
args = parser.parse_args()


def require(condition, reason):
    if not condition:
        raise SystemExit(reason)


snaps = {}
for phase, count in (("before", 2), ("registered", 3), ("after", 3)):
    path = args.directory / f"placement-{phase}.json"
    snap = snaps[phase] = json.loads(path.read_text())
    servers, buckets = snap["servers"], snap["buckets"]
    workers = {row["worker"] for row in servers.values()}
    require(len(servers) == len(workers) == count, f"{phase}: server/worker 수")
    require(all(row["ready"] for row in servers.values()),
            f"{phase}: Ready 상태가 아닌 TabletServer")
    require(set(buckets) == set(map(str, range(6))), f"{phase}: 버킷 번호")
    copies = Counter()
    leads = Counter()
    for bucket, state in buckets.items():
        replicas = set(state["replicas"])
        isr = set(state["isr"])
        require(len(state["replicas"]) == len(replicas) == 2
                and replicas == isr and state["leader"] in isr
                and all(str(sid) in servers for sid in replicas),
                f"{phase}: bucket {bucket} 할당/ISR/리더")
        copies.update(replicas)
        leads[state["leader"]] += 1
    for sid in sorted(servers, key=int):
        print(phase, "server", sid, "copies", copies[int(sid)],
              "leaders", leads[int(sid)])
    if phase == args.through:
        break
if args.through == "before":
    raise SystemExit(0)
before, registered = snaps["before"], snaps["registered"]
require(before["table_id"] == registered["table_id"],
        "테이블 ID가 바뀌었습니다.")
old = before["servers"]
require(all(registered["servers"].get(sid) == row for sid, row in old.items()),
        "기존 Pod/노드/서버 ID가 바뀌었습니다.")
for bucket, pre in before["buckets"].items():
    cur = registered["buckets"][bucket]
    require(pre["leader"] == cur["leader"]
            and set(pre["replicas"]) == set(cur["replicas"]),
            f"등록 시점 bucket {bucket} 할당/리더 변경")
if args.through == "registered":
    raise SystemExit(0)
after = snaps["after"]
require(registered["table_id"] == after["table_id"], "재배치 중 테이블 변경")
require(registered["servers"] == after["servers"], "재배치 중 서버 변경")
new, = set(registered["servers"]) - set(old)
require(any(int(new) in row["replicas"] for row in after["buckets"].values()),
        f"새 서버 {new}에 할당된 복제본이 없습니다.")

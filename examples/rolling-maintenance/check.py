"""Check a maintenance checkpoint. Optionally compare it with the last snapshot."""
import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("snapshot", type=Path)
parser.add_argument("target", type=int, choices=range(3))
parser.add_argument("--previous", type=Path, help="교체 전 표본")
args = parser.parse_args()
current = json.loads(args.snapshot.read_text())
servers = current["servers"]
target = str(args.target)

def require(ok, message):
    if not ok:
        raise SystemExit(message)

require(set(servers) == {"0", "1", "2"} and len({v["node"] for v in servers.values()}) == 3,
        "서버 또는 워커 배치를 확인하세요.")
require(all(v["ready"] and v["bound"] for v in servers.values()) and current["pdb_allowed"] >= 1,
        "모든 서버의 Ready, PVC Bound 및 허용된 eviction 수를 확인하세요.")
require(set(current["buckets"]) == {"0", "1", "2"}, "버킷 수 확인")
for bucket, state in current["buckets"].items():
    replicas, isr = set(state["replicas"]), set(state["isr"])
    require(replicas == isr == {0, 1, 2} and state["leader"] in isr, f"버킷 {bucket} 리더/ISR 확인")
    remaining = sorted(isr - {args.target})
    print(f"bucket={bucket} leader={state['leader']} isr={sorted(isr)} otherISR={remaining}")

if args.previous:
    old = json.loads(args.previous.read_text())
    require(old["table_id"] == current["table_id"], "테이블 ID가 달라졌습니다.")
    for sid, server in servers.items():
        last = old["servers"][sid]
        require((last["uid"] != server["uid"]) == (sid == target), f"교체 Pod UID 확인: {sid}")
        for key in ("pod", "node", "claim", "claim_uid", "pv"):
            require(last[key] == server[key], f"서버 {sid}: {key} 변경")
print(f"PASS server={target} pod={servers[target]['pod']} uid={servers[target]['uid']}")

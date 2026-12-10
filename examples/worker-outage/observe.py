"""Read the target worker Ready condition and the Fluss bucket state once."""
import argparse
import json
import time
import sys
from lab import Lab, command, now


def sample(lab, target):
    start = now()
    node = json.loads(command(lab.k + ["get", "node", target["target_worker"],
                                       "-o", "json"]))
    ready = next(c["status"] for c in node["status"]["conditions"] if c["type"] == "Ready")
    state = lab.zk("get", target["zk_root"] + "/buckets/0/leader_isr")
    return {"start_utc": start, "end_utc": now(), "ready": ready,
            "leader": state["leader"], "isr": state["isr"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("--wait-restored", action="store_true")
    args = parser.parse_args()
    lab = Lab(args.directory)
    target = json.loads((lab.out / "target.json").read_text())
    deadline = time.monotonic() + 150
    while True:
        row = sample(lab, target)
        print(json.dumps(row), flush=True)
        if not args.wait_restored:
            break
        if row["ready"] == "True" and set(row["isr"]) == set(target["replicas"]):
            break
        if time.monotonic() >= deadline:
            sys.exit("Ready·전체 ISR 복귀 표본을 얻지 못했습니다.")
        time.sleep(2)

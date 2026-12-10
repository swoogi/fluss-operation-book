"""Read the target worker Ready condition and the Fluss bucket state once."""
import json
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
    lab = Lab(sys.argv[1])
    print(json.dumps(sample(lab, json.loads((lab.out / "target.json").read_text()))))

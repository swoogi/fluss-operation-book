"""Look up the lab context, volume claim and replica registrations."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

NS = "fluss-volume"
POD = "tablet-server-2"
CLAIM = "data-" + POD


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def replacement_bound(before, current):
    pod = current["pods"].get(POD)
    new = current["claims"].get(CLAIM)
    old = before["claims"][CLAIM]
    return (pod is not None and pod["ready"] and pod["uid"]
            and pod["uid"] != before["pods"][POD]["uid"]
            and pod["claim"] == CLAIM and new is not None and new["phase"] == "Bound"
            and new["pv_claim_uid"] == new["uid"]
            and all(new[key] and new[key] != old[key] for key in ("uid", "pv_uid", "pv")))


class Lab:
    def __init__(self, directory):
        self.out = Path(directory)
        self.ctx = (self.out / "kube-context").read_text().strip()
        self.k = ["kubectl", "--context", self.ctx, "-n", NS, "--request-timeout=15s"]
        uid = self.obj("namespace", NS)["metadata"]["uid"]
        if uid != (self.out / "namespace-uid").read_text().strip():
            raise ValueError("실행을 시작한 네임스페이스와 다릅니다")

    def run(self, *args, data=None, timeout=22):
        return subprocess.check_output(self.k + list(args), input=data, text=True,
                                       timeout=timeout)

    def obj(self, kind, *names):
        return json.loads(self.run("get", kind, *names, "-o", "json"))

    def zk(self, op, paths):
        lines = "".join(f"{op} /fluss/{path}\n" for path in paths) + "quit\n"
        text = self.run("exec", "-i", "deployment/zk-zookeeper", "--", "zkCli.sh",
                        "-server", "localhost:2181", data=lines)
        is_record = r"^\{.*\}$" if op == "get" else r"^\[[0-9, ]*\]$"
        records = [json.loads(v) for v in text.splitlines() if re.match(is_record, v)]
        if len(records) != len(paths):
            raise ValueError(f"ZooKeeper {paths}: {len(records)} records")
        return records

    def snapshot(self):
        start = now()
        ids, = self.zk("ls", ["tabletservers/ids"])
        table, *regs = self.zk("get", ["metadata/databases/ops/tables/volume_events"]
                               + [f"tabletservers/ids/{i}" for i in ids])
        root = f"tabletservers/tables/{table['table_id']}"
        assignment, state = self.zk("get", [root, root + "/buckets/0/leader_isr"])
        servers = {}
        for sid, reg in zip(ids, regs):
            url = next(urlsplit(u) for u in reg["listeners"].split(",")
                       if urlsplit(u).scheme == "client")
            servers[str(sid)] = url.hostname.split(".")[0]
        pods = {}
        for p in self.obj("pods", "-l", "app.kubernetes.io/component=tablet")["items"]:
            claim = next(v["persistentVolumeClaim"]["claimName"] for v in p["spec"]["volumes"]
                         if v["name"] == "data")
            pods[p["metadata"]["name"]] = {"uid": p["metadata"]["uid"],
                "node": p["spec"]["nodeName"], "claim": claim,
                "ready": any(c["type"] == "Ready" and c["status"] == "True"
                             for c in p["status"]["conditions"])}
        claims = {}
        for c in self.obj("pvc")["items"]:
            meta = c["metadata"]
            pv = self.obj("pv", c["spec"]["volumeName"])
            claims[meta["name"]] = {"uid": meta["uid"], "pv": pv["metadata"]["name"],
                "pv_uid": pv["metadata"]["uid"], "phase": c["status"]["phase"],
                "policy": pv["spec"]["persistentVolumeReclaimPolicy"],
                "pv_claim_uid": pv["spec"]["claimRef"]["uid"]}
        return {"start_utc": start, "end_utc": now(), "context": self.ctx,
                "table_id": table["table_id"], "assigned": assignment["buckets"]["0"],
                "leader": state["leader"], "isr": state["isr"], "servers": servers,
                "pods": pods, "claims": claims}

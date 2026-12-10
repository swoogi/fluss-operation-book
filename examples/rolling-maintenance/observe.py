"""Read Kubernetes identities and the three-bucket Fluss table without changing either."""
import argparse
from datetime import datetime, timezone
import json
import subprocess
from urllib.parse import urlsplit

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("context")
args = parser.parse_args()
kubectl = ["kubectl", "--context", args.context, "-n", "fluss-roll",
           "--request-timeout=15s"]

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def get(kind, *args):
    raw = subprocess.check_output(kubectl + ["get", kind, *args, "-o", "json"],
                                  text=True, timeout=20)
    return json.loads(raw)

def zk(paths):
    commands = "".join(f"get /fluss/{path}\n" for path in paths) + "quit\n"
    raw = subprocess.run(kubectl + ["exec", "-i", "deployment/zk-zookeeper", "--",
                         "zkCli.sh", "-server", "localhost:2181"], input=commands,
                         capture_output=True, text=True, timeout=20, check=True)
    records = [json.loads(line) for line in raw.stdout.splitlines() if line.startswith("{")]
    if len(records) != len(paths):
        raise RuntimeError(f"Fluss metadata unavailable: {paths}")
    return records

start = now()
pods = {p["metadata"]["name"]: p for p in get("pods", "-l",
        "app.kubernetes.io/component=tablet")["items"]}
claims = {p["metadata"]["name"]: p for p in get("pvc")["items"]}
table, *registrations = zk(["metadata/databases/ops/tables/roll_events"]
                            + [f"tabletservers/ids/{sid}" for sid in range(3)])
servers = {}
for sid, record in enumerate(registrations):
    listener = next(urlsplit(url) for url in record["listeners"].split(",")
                    if urlsplit(url).scheme == "client")
    name = listener.hostname.split(".")[0]
    pod = pods[name]
    claim = next(vol["persistentVolumeClaim"]["claimName"] for vol in pod["spec"]["volumes"]
                 if vol["name"] == "data")
    pvc = claims[claim]
    ready = any(c["type"] == "Ready" and c["status"] == "True"
                for c in pod["status"]["conditions"])
    servers[sid] = {"pod": name, "uid": pod["metadata"]["uid"],
                    "node": pod["spec"]["nodeName"], "ready": ready,
                    "claim": claim, "claim_uid": pvc["metadata"]["uid"],
                    "pv": pvc["spec"]["volumeName"], "bound": pvc["status"]["phase"] == "Bound"}
root = f"tabletservers/tables/{table['table_id']}"
assignment, *states = zk([root] + [f"{root}/buckets/{b}/leader_isr" for b in range(3)])
buckets = {b: {"replicas": assignment["buckets"][str(b)],
               "leader": s["leader"], "isr": s["isr"]} for b, s in enumerate(states)}
pdb = get("pdb", "tablet-server")
print(json.dumps({"start_utc": start, "end_utc": now(), "table_id": table["table_id"],
                  "pdb_allowed": pdb["status"]["disruptionsAllowed"], "servers": servers,
                  "buckets": buckets}, indent=2))

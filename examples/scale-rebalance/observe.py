"""Read the registration, assignment and ISR of ops.scale_events as JSON."""
import argparse
from datetime import datetime, timezone
import json
import re
import subprocess
from urllib.parse import urlsplit

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("context")
args = parser.parse_args()
k = ["kubectl", "--context", args.context, "-n", "fluss-scale",
     "--request-timeout=12s"]


def run(*arguments):
    return subprocess.check_output(k + list(arguments), text=True, timeout=18)


def zk(command, path):
    output = run("exec", "deployment/zk-zookeeper", "--", "zkCli.sh", "-server",
                 "localhost:2181", command, "/fluss/" + path)
    for line in output.splitlines():
        if command == "get" and line.startswith("{"):
            return json.loads(line)
        if command == "ls" and re.fullmatch(r"\[[\d, ]*\]", line):
            return json.loads(line)
    raise ValueError(f"No ZooKeeper record for {command} /fluss/{path}")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


start = now()
pods = json.loads(run("get", "pods", "-l",
                      "app.kubernetes.io/component=tablet", "-o", "json"))
pods = {p["metadata"]["name"]: p for p in pods["items"]}
servers = {}
for sid in sorted(zk("ls", "tabletservers/ids")):
    record = zk("get", f"tabletservers/ids/{sid}")
    urls = (urlsplit(item) for item in record["listeners"].split(","))
    client = next(url for url in urls if url.scheme == "client")
    pod = client.hostname.split(".")[0]
    obj = pods[pod]
    ready = any(c["type"] == "Ready" and c["status"] == "True"
                for c in obj["status"]["conditions"])
    status = obj["status"]["containerStatuses"]
    servers[sid] = {"pod": pod, "worker": obj["spec"]["nodeName"],
                    "pod_uid": obj["metadata"]["uid"], "ready": ready,
                    "restarts": sum(c["restartCount"] for c in status)}
table = zk("get", "metadata/databases/ops/tables/scale_events")
root = f"tabletservers/tables/{table['table_id']}"
assignments = zk("get", root)["buckets"]
buckets = {}
for bucket in sorted(assignments, key=int):
    replicas = assignments[bucket]
    state = zk("get", f"{root}/buckets/{bucket}/leader_isr")
    buckets[bucket] = {"replicas": replicas, "leader": state["leader"],
                       "isr": state["isr"]}
print(json.dumps({"start_utc": start, "end_utc": now(),
                  "table_id": table["table_id"], "servers": servers,
                  "buckets": buckets}, indent=2))

"""Join Fluss 1.0 registration/assignment data with the actual Kubernetes Pods."""
import argparse
import json
import re
import subprocess
import sys
from urllib.parse import urlsplit

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("context", help="kubectl context containing fluss-placement")
args = parser.parse_args()
kubectl = ["kubectl", "--context", args.context, "-n", "fluss-placement",
           "--request-timeout=12s"]


def run(*arguments):
    return subprocess.check_output([*kubectl, *arguments], text=True, timeout=18)


def zk(command, path):
    output = run("exec", "deployment/zk-zookeeper", "--", "zkCli.sh", "-server",
                 "localhost:2181", command, "/fluss/" + path)
    for line in output.splitlines():
        if command == "get" and line.startswith("{"):
            return json.loads(line)
        if command == "ls" and re.fullmatch(r"\[[\d, ]*\]", line):
            return json.loads(line)
    sys.exit(f"ZooKeeper {command} /fluss/{path} returned no matching record")


pods = json.loads(run("get", "pods", "-l", "app.kubernetes.io/instance=fluss",
                      "-o", "json"))["items"]
nodes = {p["metadata"]["name"]: p["spec"]["nodeName"] for p in pods}
table = zk("get", "metadata/databases/ops/tables/placement_probe")
root = f"tabletservers/tables/{table['table_id']}"
assignment = zk("get", root)["buckets"]
workers = {}
print("coordinator-server-0", nodes["coordinator-server-0"])
print("server_id  pod  node")
for sid in sorted(zk("ls", "tabletservers/ids")):
    registration = zk("get", f"tabletservers/ids/{sid}")
    listeners = [urlsplit(uri) for uri in registration["listeners"].split(",")]
    client = next(uri for uri in listeners if uri.scheme == "client")
    pod = client.hostname.split(".")[0]
    workers[sid] = nodes[pod]
    print(sid, pod, workers[sid])

print(f"table_id={table['table_id']} buckets={table['bucket_count']}")
print("bucket  leader  replicas  isr  distinct_workers")
complete = len(workers) == len(set(workers.values())) == 3
complete &= set(assignment) == {"0", "1", "2"} and table["bucket_count"] == 3
for bucket, replicas in sorted(assignment.items(), key=lambda item: int(item[0])):
    state = zk("get", f"{root}/buckets/{bucket}/leader_isr")
    isr, leader = state["isr"], state["leader"]
    locations = {workers[sid] for sid in replicas}
    print(bucket, leader, replicas, isr, len(locations))
    complete &= (len(replicas) == len(locations) == 2
                 and set(replicas) == set(isr) and leader in isr)
if not complete:
    sys.exit("Placement or ISR differs from the expected three-worker lab state.")

"""Read one snapshot of filesystem headroom, local bucket files and replica state."""
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

out = Path(sys.argv[1])
ns = "fluss-capacity"
k = ["kubectl", "--kubeconfig", str(out / "kubeconfig"), "--context",
     "kind-" + (out / "kind-name").read_text().strip(), "-n", ns,
     "--request-timeout=15s"]


def run(*args):
    return subprocess.check_output(k + list(args), text=True, timeout=20).strip()


uid = (out / "namespace-uid").read_text().strip()
if not uid or uid != run("get", "ns", ns, "-o", "jsonpath={.metadata.uid}"):
    sys.exit("실습 네임스페이스가 달라졌습니다.")


def zk(path, action="get"):
    result = run("exec", "deployment/zk-zookeeper", "--", "zkCli.sh", "-server",
                 "localhost:2181", action, "/fluss/" + path)
    for line in result.splitlines():
        if line.startswith("{") or re.fullmatch(r"\[[0-9, ]*\]", line):
            return json.loads(line)
    raise ValueError("Fluss metadata unavailable: " + path)


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


start = utc()
table = zk("metadata/databases/ops/tables/capacity_events")
table_id = table["table_id"]
root = f"tabletservers/tables/{table_id}"
assignment = zk(root)["buckets"]["0"]
bucket = zk(root + "/buckets/0/leader_isr")
pods = {p["metadata"]["name"]: p for p in json.loads(run(
    "get", "pods", "-l", "app.kubernetes.io/component=tablet", "-o", "json"))["items"]}
claims = {p["metadata"]["name"]: p for p in json.loads(run("get", "pvc", "-o", "json"))["items"]}
pressure = {n["metadata"]["name"]: next(c["status"] for c in n["status"]["conditions"]
               if c["type"] == "DiskPressure") for n in json.loads(run("get", "nodes", "-o", "json"))["items"]}
servers = []
for sid in sorted(zk("tabletservers/ids", "ls")):
    urls = (urlsplit(url) for url in zk(f"tabletservers/ids/{sid}")["listeners"].split(","))
    pod_name = next(url.hostname.split(".")[0] for url in urls if url.scheme == "client")
    pod = pods[pod_name]
    claim = next(v["persistentVolumeClaim"]["claimName"] for v in pod["spec"]["volumes"]
                 if v["name"] == "data")
    df = run("exec", pod_name, "--", "df", "-Pk", "/tmp/fluss/data").splitlines()[-1].split()
    worker = pod["spec"]["nodeName"]
    expected = (out / (worker + ".device")).read_text().strip()
    if not re.fullmatch(r"/dev/loop[0-9]+", df[0]) or df[0] != expected:
        sys.exit(f"{pod_name}: 전용 ext4 마운트를 확인하세요: {df}")
    prefix = f"./ops/capacity_events-{table_id}/log-0/*.log"
    output = run("exec", pod_name, "--", "sh", "-ec",
                 'cd /tmp/fluss/data; find . -type f -path "$1" -printf "%s %b\\n"',
                 "sh", prefix)
    sizes = [list(map(int, line.split())) for line in output.splitlines()]
    servers.append(dict(server_id=sid, pod=pod_name, pod_uid=pod["metadata"]["uid"],
                        worker=worker, disk_pressure=pressure[worker], claim=claim,
                        pv=claims[claim]["spec"]["volumeName"], filesystem=df[0],
                        total_bytes=int(df[1]) * 1024, used_bytes=int(df[2]) * 1024,
                        available_bytes=int(df[3]) * 1024, log_count=len(sizes),
                        log_bytes=sum(length for length, _ in sizes),
                        log_allocated_bytes=sum(blocks * 512 for _, blocks in sizes),
                        bucket_replica=sid in assignment))
print(json.dumps(dict(start_utc=start, end_utc=utc(), table_id=table_id,
                      replicas=assignment, leader=bucket["leader"], isr=bucket["isr"],
                      servers=servers), indent=2))
print("worker  replica  log_bytes  available_bytes  filesystem", file=sys.stderr)
for server in servers:
    print(server["worker"], server["bucket_replica"], server["log_bytes"],
          server["available_bytes"], server["filesystem"], file=sys.stderr)

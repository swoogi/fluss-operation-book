"""Read two Fluss Prometheus endpoints and their Kubernetes process identities."""
import argparse
import json
import math
import re
import subprocess
from datetime import datetime, timezone

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("context", help="Kubernetes context with namespace fluss-baseline")
args = parser.parse_args()
namespace = "fluss-baseline"
k = ["kubectl", "--context", args.context, "-n", namespace, "--request-timeout=10s"]
table_labels = {"database": "ops", "table": "baseline_events"}
bucket_labels = {**table_labels, "bucket": "0"}
metrics = {
    "coordinator-server-0": {
        "fluss_coordinator_activeTabletServerCount": {},
        "fluss_coordinator_offlineBucketCount": {},
    },
    "tablet-server-0": {
        "fluss_tabletserver_leaderCount": {},
        "fluss_tabletserver_replicaCount": {},
        "fluss_tabletserver_underReplicated": {},
        "fluss_tabletserver_table_messagesInPerSecond": {**table_labels, "tablet_type": "log"},
        "fluss_tabletserver_table_bucket_log_startOffset": bucket_labels,
        "fluss_tabletserver_table_bucket_log_endOffset": bucket_labels,
    },
}


def query(*arguments):
    return subprocess.check_output([*k, *arguments], text=True, timeout=15)


def identity(name):
    pod = json.loads(query("get", "pod", name, "-o", "json"))
    status = pod["status"]["containerStatuses"][0]
    return {"uid": pod["metadata"]["uid"], "ready": status["ready"],
            "restarts": status["restartCount"], "container_id": status["containerID"]}


def collect(name, wanted):
    before = identity(name)
    started = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    endpoint = f"/api/v1/namespaces/{namespace}/pods/{name}:9249/proxy/metrics"
    body = query("get", "--raw", endpoint)
    finished = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    if before != identity(name):
        raise SystemExit(f"{name}: Pod status or container changed during scrape; repeat")
    found = {}
    for line in body.splitlines():
        series, _, remainder = line.partition("{")
        if series not in wanted:
            continue
        raw_labels, value = remainder.rsplit("}", 1)
        # These Fluss labels are fixed lab identifiers, DNS names and IPs.
        labels = dict(re.findall(r'(\w+)="([^"\\]*)"', raw_labels))
        if any(labels.get(key) != val for key, val in wanted[series].items()):
            continue
        if series in found or not math.isfinite(float(value)):
            raise SystemExit(f"{name}: duplicate or non-finite sample for {series}")
        found[series] = {"labels": labels, "value": float(value)}
    missing = set(wanted) - set(found)
    if missing:
        raise SystemExit(f"{name}: missing series {sorted(missing)}; retry after table creation")
    return {**before, "scrape_start_utc": started, "scrape_end_utc": finished, "metrics": found}


print(json.dumps({pod: collect(pod, wanted) for pod, wanted in metrics.items()},
                 indent=2, ensure_ascii=False))

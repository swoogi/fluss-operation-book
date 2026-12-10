"""Prepare the table, baseline and identity of the bucket leader's kind worker."""
import json
import sys
from urllib.parse import urlsplit
from lab import BASE, Lab, command

lab = Lab(sys.argv[1])
lab.validate_kind()
if not lab.sql("create", (BASE / "sql/create.sql").read_text()):
    sys.exit("테이블 생성 실패: create.txt 확인")
if not (lab.write(1001, "before") and lab.read("read-before", "before")):
    sys.exit("기준 쓰기·읽기 실패")
table = lab.zk("get", "metadata/databases/ops/tables/outage_events")
root = f"tabletservers/tables/{table['table_id']}"
assignment = lab.zk("get", root)["buckets"]["0"]
state = lab.zk("get", root + "/buckets/0/leader_isr")
leader = state["leader"]
if len(set(assignment)) != 3 or set(assignment) != set(state["isr"]) or leader not in assignment:
    sys.exit("버킷 0의 할당과 ISR에 세 서버가 모두 필요합니다")
pods = json.loads(command(lab.k + ["get", "pods", "-o", "json"]))["items"]
hosts = {p["metadata"]["name"]: p["spec"]["nodeName"] for p in pods}
servers = {}
for sid in lab.zk("ls", "tabletservers/ids"):
    record = lab.zk("get", f"tabletservers/ids/{sid}")
    listeners = [urlsplit(u) for u in record["listeners"].split(",")]
    pod = next(u.hostname.split(".")[0] for u in listeners if u.scheme == "client")
    servers[sid] = {"pod": pod, "worker": hosts[pod]}
if len(servers) != 3 or len({s["worker"] for s in servers.values()}) != 3:
    sys.exit("서로 다른 워커의 TabletServer 세 대가 필요합니다")
worker = servers[leader]["worker"]
control, = [n["metadata"]["name"] for n in json.loads(command(lab.k + [
    "get", "nodes", "-l", "node-role.kubernetes.io/control-plane", "-o", "json"]))["items"]]
if any(hosts[p] != control for p in hosts if not p.startswith("tablet-server-")):
    sys.exit("클라이언트·CoordinatorServer·ZooKeeper의 위치를 확인하세요")
obj = lab.container(worker)
record = {"bucket": 0, "table_id": table["table_id"], "zk_root": root,
          "replicas": assignment, "leader": leader, "isr": state["isr"],
          "servers": servers, "pods": hosts, "control_plane": control,
          "target_worker": worker, "target_container": obj["Id"]}
with (lab.out / "target.json").open("x") as f:
    json.dump(record, f, indent=2)
print(json.dumps(record, indent=2))

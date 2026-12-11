"""Check the replacement Pod and its PVC/PV before opening the SQL session."""
import sys
from pathlib import Path

def read_fields(path):
    return dict(line.split("=", 1) for line in path.read_text().splitlines())

record = Path(sys.argv[1])
before, after = [read_fields(record / name) for name in ("before.txt", "after.txt")]
if not before.get("pod_uid") or not after.get("pod_uid") or before["pod_uid"] == after["pod_uid"]:
    sys.exit("새 Pod의 UID를 확인하세요.")
for field in ("claim", "claim_uid", "pv", "pv_uid"):
    if not before.get(field) or before[field] != after.get(field):
        sys.exit(f"교체 전후 {field}가 일치하지 않습니다.")
for state in (before, after):
    if state.get("claim_phase") != "Bound" or state.get("claim_ref_uid") != state["claim_uid"]:
        sys.exit("PVC의 바인딩과 PV의 claimRef UID를 확인하세요.")
print("대상  교체 전 UID  교체 후 UID")
for label, field in (("Pod", "pod_uid"), ("PVC", "claim_uid"), ("PV", "pv_uid")):
    print(label, before[field], after[field])
print("새 Pod UID와 같은 PVC·PV 연결 확인")

"""Inject a single volume loss only in the isolated kind lab."""
import argparse
import json
import re
import subprocess
from lab import Lab, NS, POD, CLAIM


def require(ok, msg):
    if not ok:
        raise SystemExit(msg)


def verify_kind(lab):
    name = (lab.out / "lab").read_text().strip()
    require(re.fullmatch(r"fluss-volume-[a-z0-9-]+", name) and lab.ctx == "kind-" + name,
            "지정한 전용 kind 이름과 컨텍스트를 확인하세요")
    cfg = subprocess.check_output(["kind", "get", "kubeconfig", "--name", name],
                                  text=True, timeout=15)
    query = ["get", "ns", "kube-system", "-o", "jsonpath={.metadata.uid}"]
    uid = subprocess.check_output(["kubectl", "--kubeconfig=/dev/stdin"] + query,
                                  input=cfg, text=True, timeout=15)
    require(uid and uid == lab.run(*query), "kind와 kubectl의 클러스터가 다릅니다")


def remaining(s, target):
    return set(s["isr"]) == set(s["assigned"]) - {target} and s["leader"] in s["isr"]


p = argparse.ArgumentParser(description=__doc__)
p.add_argument("directory")
p.add_argument("action", choices=["detach", "lose", "restore"])
args = p.parse_args()
lab = Lab(args.directory)
verify_kind(lab)
baseline = json.loads((lab.out / "before.json").read_text())
current = lab.snapshot()
old = baseline["claims"][CLAIM]
target, = [int(i) for i, pod in baseline["servers"].items() if pod == POD]
require(baseline["context"] == current["context"] and
        baseline["table_id"] == current["table_id"], "기준 클러스터·테이블 확인")
require(baseline["pods"][POD]["claim"] == CLAIM and len(baseline["assigned"]) == 3
        and target in baseline["assigned"], "손실 대상으로 기록한 볼륨과 복제 계수 확인")
require(set(current["assigned"]) == set(baseline["assigned"]), "버킷 할당 변경")
for claim, identity in baseline["claims"].items():
    if claim != CLAIM:
        require(current["claims"].get(claim) == identity, f"생존 볼륨 변경: {claim}")
if args.action == "detach":
    require(set(current["isr"]) == set(current["assigned"]) and
            current["leader"] in current["isr"] and
            current["pods"][POD] == baseline["pods"][POD] and
            current["claims"][CLAIM] == old, "교체 전 리더·ISR·Pod·PVC 확인")
    print(lab.run("scale", "sts/tablet-server", "--current-replicas=3", "--replicas=2"))
elif args.action == "lose":
    require(remaining(current, target) and POD not in current["pods"] and
            str(target) not in current["servers"] and
            lab.obj("sts", "tablet-server")["spec"]["replicas"] == 2,
            "대상 Pod 퇴장·생존 리더·ISR 2 확인")
    require(old == current["claims"].get(CLAIM) and old["policy"] == "Delete" and
            old["uid"] == old["pv_claim_uid"], "PVC/PV UID·회수 정책 확인")
    options = {"kind": "DeleteOptions", "apiVersion": "v1",
               "preconditions": {"uid": old["uid"]}}
    path = f"/api/v1/namespaces/{NS}/persistentvolumeclaims/{CLAIM}"
    print(lab.run("delete", "--raw", path, "-f", "-", data=json.dumps(options)))
else:
    require(remaining(current, target) and POD not in current["pods"]
            and CLAIM not in current["claims"] and
            not lab.run("get", "pv", old["pv"], "--ignore-not-found", "-o", "name").strip(),
            "대상 PVC·PV 삭제와 생존 복제본 확인")
    print(lab.run("scale", "sts/tablet-server", "--current-replicas=2", "--replicas=3"))

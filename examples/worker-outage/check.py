"""Reconcile each completed read with the writes known at its start."""
from lab import checked_rows
from down_samples import down_samples, read_records
from datetime import datetime
import json
from pathlib import Path
import re
import sys

out = Path(sys.argv[1])
requests = read_records(out / "requests.jsonl")
attempts = {r["event_id"]: r for r in requests
            if r.get("event_id") is not None and r["action"] == "start"}
confirmed = {r["event_id"] for r in requests if r.get("event_id") and r.get("confirmed")}
final_reads = [r["label"] for r in requests if r.get("confirmed") and
               re.fullmatch(r"read-final(?:-\d+)?", r.get("label", ""))]
if not final_reads:
    sys.exit("완료 응답을 받은 최종 SQL 조회가 없습니다")
reads = {}
for request in requests:
    label = request.get("label", "")
    if request.get("row_error"):
        sys.exit(request["row_error"])
    if not (label.startswith("read-") and request.get("confirmed")):
        continue
    text = (out / (label + ".txt")).read_text()
    try:
        reads[label] = checked_rows(text, requests, label)
    except ValueError as error:
        sys.exit(str(error))
    if request["phase"] == "down":
        print(label, "verified IDs", sorted(reads[label]))
counts = reads[final_reads[-1]]
for event_id, attempt in attempts.items():
    print(event_id, attempt["phase"], "confirmed" if event_id in confirmed else "unconfirmed",
          "final rows", counts[event_id])
if not (1001 in confirmed and confirmed & {1004, 1006} and confirmed & {1003, 1005}):
    sys.exit("기준·워커 중단·복구 구간의 쓰기 응답 확인 필요")
times = {r["action"]: datetime.fromisoformat(r["utc"]) for r in requests
         if r["action"] in {"stop-returned", "start-request", "start-returned"}}
target = json.loads((out / "target.json").read_text())
timeline = read_records(out / "timeline.jsonl")
down = down_samples(requests, timeline)
if not any(set(r["isr"]) == set(target["replicas"]) - {target["leader"]}
           and r["leader"] in r["isr"] for r in down):
    sys.exit("중단 중 대체 리더 및 동기 복제본 두 개를 확인하지 못했습니다")
restored = [r for r in timeline if r.get("ready") == "True" and
            datetime.fromisoformat(r["start_utc"]) >= times["start-returned"]]
if not any(set(r["isr"]) == set(target["replicas"]) and r["leader"] in r["isr"]
           for r in restored):
    sys.exit("복귀 후 세 서버의 ISR 및 Ready 상태를 확인하지 못했습니다")
starts = {r["label"]: datetime.fromisoformat(r["utc"]) for r in requests if r["action"] == "start"}
for action in ("read", "write"):
    if not any(r.get("phase") in {"down", "down_retry"} and r.get("confirmed") and
               r["label"].startswith(action) and times["stop-returned"] <= starts[r["label"]]
               <= datetime.fromisoformat(r["utc"]) <= times["start-request"] for r in requests):
        sys.exit("워커가 멈춘 동안 확인할 성공 응답이 없습니다: " + action)
print("confirmed writes matched once; all attempted IDs reconciled")
print("worker stopped: replacement leader, ISR 2 and both SQL probes confirmed")
print("worker started: Node Ready and ISR 3 observed")

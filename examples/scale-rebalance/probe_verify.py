"""Reconcile each append attempt with the continuous reader and a fresh bounded SQL read."""
import csv
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sql_result import read_event_rows

out = Path(sys.argv[1])
exit_code = out / "probe-exit-code"
if exit_code.exists() and exit_code.read_text().strip() != "0":
    raise SystemExit("관측 프로세스가 정상 종료되지 않았습니다. 부분 표본을 보존하세요.")
attempts = {}
seen = Counter()
polls = Counter()
with (out / "probe.tsv").open() as source:
    for event in csv.DictReader(source, delimiter="\t"):
        event_id = int(event["id"])
        if event["op"] == "write":
            if event_id in attempts:
                sys.exit(f"Duplicate attempt ID {event_id}")
            attempts[event_id] = event["status"]
        elif event["op"] == "poll":
            polls[event["status"]] += 1
        elif event["op"] == "row" and event_id >= 810000:
            seen[event_id, event["detail"]] += 1

rows = Counter((int(i), note) for i, note in read_event_rows(out / "probe-final.txt"))
confirmed = {(i, f"probe-{i}") for i, status in attempts.items() if status == "ok"}
possible = {(i, f"probe-{i}") for i in attempts}
statuses = Counter(attempts.values())
print("writes", dict(statuses), "polls", dict(polls))
print("fresh rows", sum(rows.values()), "stream rows", sum(seen.values()),
      "unconfirmed IDs present in fresh read", sorted(i for i, note in rows.keys() - confirmed))
if not confirmed or not confirmed <= rows.keys() or not rows.keys() <= possible:
    sys.exit("Final read does not match attempted IDs, acknowledgements or expected notes.")
if any(n != 1 for n in rows.values()) or seen != rows:
    sys.exit("Duplicate rows or mismatch between the continuous and fresh SQL reads.")
print("PASS: every confirmed ID and note read exactly once, all observed rows reconciled.")

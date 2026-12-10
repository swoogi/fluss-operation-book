"""Reconcile each append attempt with the continuous reader and a fresh bounded SQL read."""
import csv
from collections import Counter
from pathlib import Path
import re
import sys

out = Path(sys.argv[1])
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

final = (out / "probe-final.txt").read_text()
if "[ERROR]" in final or "rows in set" not in final and "row in set" not in final:
    sys.exit("Fresh SQL result incomplete. Inspect probe-final.txt.")
rows = Counter(
    (int(i), value.strip()) for i, value in re.findall(r"^\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|$", final, re.M)
)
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

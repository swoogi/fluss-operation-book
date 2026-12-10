"""Compare saved samples and SQL results for the six-event baseline run."""
import json
import re
import sys
from pathlib import Path

out = Path(sys.argv[1])
before, after = (json.loads((out / f"{phase}.json").read_text()) for phase in ("before", "after"))


def require(condition, message):
    if not condition:
        sys.exit(message)


values = {}
for name in ("coordinator-server-0", "tablet-server-0"):
    first, last = before[name], after[name]
    require(first["ready"] and last["ready"], f"{name}: not Ready at both observations")
    require(all(first[key] == last[key] for key in ("uid", "restarts", "container_id")),
            f"{name}: process changed between observations")
    require(first["scrape_end_utc"] < last["scrape_start_utc"], f"{name}: sample order")
    require(first["metrics"].keys() == last["metrics"].keys(), f"{name}: different series")
    for metric, sample in first["metrics"].items():
        end = last["metrics"][metric]
        require(sample["labels"] == end["labels"], f"{metric}: labels changed")
        values[metric] = (sample["value"], end["value"])

expected_metrics = {
    "fluss_coordinator_activeTabletServerCount": (1, 1),
    "fluss_coordinator_offlineBucketCount": (0, 0),
    "fluss_tabletserver_leaderCount": (1, 1),
    "fluss_tabletserver_replicaCount": (1, 1),
    "fluss_tabletserver_underReplicated": (0, 0),
    "fluss_tabletserver_table_bucket_log_startOffset": (0, 0),
    "fluss_tabletserver_table_bucket_log_endOffset": (0, 6),
}
for metric, expected in expected_metrics.items():
    require(values.get(metric) == expected, f"{metric}: expected {expected}, got {values.get(metric)}")
rate = values["fluss_tabletserver_table_messagesInPerSecond"]

create, write, read = ((out / file).read_text() for file in ("create-sql.log", "write.log", "read.log"))
require(all("[ERROR]" not in log for log in (create, write, read)), "SQL error in saved output")
require("Complete execution of the SQL update statement." in write, "INSERT did not finish")
expected = [(str(i), f"sample-{i}") for i in range(601, 607)]
rows = []
for line in read.splitlines():
    if line.strip().startswith("|"):
        fields = tuple(column.strip() for column in line.strip().strip("|").split("|"))
        if fields != ("event_id", "note"):
            rows.append(fields)
require(rows == expected and re.search(r"(?m)^6 rows in set\b", read), f"Unexpected SQL rows: {rows}")
print("same_processes=yes same_labels=yes")
print("local_end_offset=0->6 delta=6")
print(f"table_messages_per_second={rate[0]}->{rate[1]}")
print("rows=6 event_ids=601..606 notes_match=yes")

"""Check saved SQL results, table metadata and server process identities."""
import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sql_result import parse_sql_table, read_sql_table

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", type=Path)
parser.add_argument("--legacy-combined", action="store_true",
                    help="출처 열이 없는 과거 SQL 기록에서 합산 행만 비교합니다.")
args = parser.parse_args()
out = args.directory
tables = ["original_events", "pending_events", "changed_events", "restored_events"]
samples = [
    ("01-before.txt", "baseline", 1, 1, [1]),
    ("02-pending.txt", "pending", 3, 1, [1, 1]),
    ("03-changed.txt", "changed", 3, 3, [1, 1, 3]),
    ("04-rolled.txt", None, 1, None, []),
    ("05-restored.txt", "restored", 1, 1, [1, 1, 3, 1]),
]


def check(condition, message):
    if not condition:
        sys.exit(message)


cs, ts = [], []
table_ids = {}
for snap, stage, configmap, active, buckets in samples:
    text = (out / snap).read_text()
    check(f"default.bucket.number: {configmap}\n" in text, snap + ": ConfigMap")
    if stage is not None:
        sql = (out / (stage + "-sql.log")).read_text()
        if stage == "baseline":
            select_log, call, sql = sql.partition("Flink SQL> CALL sys.get_cluster_configs(")
            check(bool(call), stage + ": missing configuration query")
            result = parse_sql_table(select_log, ("event_id", "note"), stage)
            check(result == [("701", "before")], stage + ": baseline SQL rows")
        result = parse_sql_table(sql, ("config_key", "config_value", "config_source"), stage)
        check(result == [("default.bucket.number", str(active), "INITIAL_SERVER_CONFIG")],
              stage + ": active default")
    metadata = re.findall(r"^(\w+) table_id=(\d+) buckets=(\d+)$", text, re.M)
    check([(name, count) for name, _, count in metadata] == list(zip(tables, map(str, buckets))),
          snap + ": table names and bucket counts")
    for name, table_id, _ in metadata:
        check(table_ids.setdefault(name, table_id) == table_id, snap + ": table ID changed for " + name)
    check(len(set(table_ids.values())) == len(table_ids), snap + ": duplicate table ID")
    for kind, history in [("coordinator", cs), ("tablet", ts)]:
        result = re.search(rf"^{kind}-server-0\s+(\S+)\s+(\S+)\s+(\d+)$", text, re.M)
        check(result is not None, snap + ": " + kind)
        history.append(result.groups())
check(cs[0] == cs[1] and cs[2] == cs[3] and len({entry[0] for entry in cs}) == 3,
      "Coordinator pod identity across config changes")
check(len(set(ts)) == 1, "Tablet pod identity, container start and restarts")
expected = [("original_events", "701", "before"), ("original_events", "702", "after-change"),
            ("changed_events", "703", "three-buckets")]
header = ("event_id", "note")
if args.legacy_combined:
    expected = [row[1:] for row in expected]
else:
    header = ("source_table", *header)
for file in ["read-three.log", "read-one.log"]:
    check(read_sql_table(out / file, header) == expected, file + ": SQL rows differ from " + str(expected))
print("ConfigMap 1/3/3/1/1, active default 1/1/3/1; bucket counts 1/1/3/1.")
print("Table IDs retained:", ", ".join(f"{name}={value}" for name, value in table_ids.items()))
print("Both processes retained their identities across rollback; Coordinator replaced twice.")
if args.legacy_combined:
    print("Legacy combined results: 701, 702, 703 once each; source table unverified.")
else:
    print("Both fresh reads: original_events=701,702; changed_events=703, once each.")

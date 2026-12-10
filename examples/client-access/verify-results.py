"""Read the saved SQL output and compare identity and table access."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sql_result import read_sql_table


def require(condition, message):
    if not condition:
        raise SystemExit(message)


out = Path(sys.argv[1])
escape = re.compile(r"\x1b\[[0-9;]*m")


def read(name):
    return escape.sub("", (out / (name + ".log")).read_text(errors="replace"))


target = 'resource="cluster.fluss.probe_events";permission="ALLOW";principal="User:reader";'
for name, expected in [
    ("initial-acl", ["DESCRIBE"]),
    ("granted-acl", ["DESCRIBE", "READ"]),
    ("revoked-acl", ["DESCRIBE"]),
]:
    rows = read_sql_table(out / (name + ".log"), ("result",))
    expected_acls = sorted(target + f'operation="{op}";host="*"' for op in expected)
    require(sorted(row[0] for row in rows) == expected_acls,
            f"{name}: unexpected reader ACL on fluss.probe_events")

result = read("invalid")
require("[ERROR]" in result and "Authentication failed: Invalid username or password" in result
        and not re.search(r"(?m)^\|", result),
        "invalid: missing authentication error")
expected_schema = [("event_id", "BIGINT", "TRUE", "", "", ""), ("note", "STRING", "TRUE", "", "", "")]
for name in ["describe", "after-describe"]:
    rows = read_sql_table(out / (name + ".log"), ("name", "type", "null", "key", "extras", "watermark"))
    require(rows == expected_schema,
            f"{name}: expected event_id BIGINT and note STRING in that order")

for name in ["before-read", "after-read"]:
    result = read(name)
    require("[ERROR]" in result and "No permission to READ table probe_events in database fluss" in result
            and not re.search(r"(?m)^\|", result), f"{name}: missing table read denial or unexpected result")
rows = read_sql_table(out / "allowed.log", ("event_id", "note"))
require(rows == [("1", "access-check")], "allowed: expected one access-check row")
print("acl=DESCRIBE -> DESCRIBE,READ -> DESCRIBE")
print("invalid_login=rejected schema_before_and_after=2_columns")
print("read_before=denied read_granted=1/access-check read_revoked=denied")

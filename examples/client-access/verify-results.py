"""Read the saved SQL output and compare identity and table access."""
import re
import sys
from pathlib import Path


def require(condition, message):
    if not condition:
        raise SystemExit(message)


out = Path(sys.argv[1])
escape = re.compile(r"\x1b\[[0-9;]*m")


def read(name):
    return escape.sub("", (out / (name + ".log")).read_text(errors="replace"))


target = 'resource="cluster.fluss.probe_events";permission="ALLOW";principal="User:reader";'
op_pattern = re.compile(re.escape(target) + r'operation="([A-Z]+)";host="\*"')
for name, expected in [
    ("initial-acl", ["DESCRIBE"]),
    ("granted-acl", ["DESCRIBE", "READ"]),
    ("revoked-acl", ["DESCRIBE"]),
]:
    result = read(name)
    require("[ERROR]" not in result and sorted(op_pattern.findall(result)) == expected,
            f"{name}: unexpected reader ACL on fluss.probe_events")

result = read("invalid")
require("[ERROR]" in result and "Authentication failed: Invalid username or password" in result,
        "invalid: missing authentication error")
for name in ["describe", "after-describe"]:
    result = read(name)
    for column, dtype in [("event_id", "BIGINT"), ("note", "STRING")]:
        require(re.search(rf"(?m)^\|\s*{column}\s*\|\s*{dtype}\s*\|", result),
                f"{name}: missing {column} {dtype}")
    require("[ERROR]" not in result, f"{name}: unexpected SQL error")

row = re.compile(r"(?m)^\|\s*1\s*\|\s*access-check\s*\|\s*$")
for name in ["before-read", "after-read"]:
    result = read(name)
    require("[ERROR]" in result and "No permission to READ table probe_events in database fluss" in result
            and not row.search(result), f"{name}: missing table read denial")
result = read("allowed")
require("[ERROR]" not in result and len(row.findall(result)) == 1 and "1 row in set" in result,
        "allowed: expected one access-check row")
print("acl=DESCRIBE -> DESCRIBE,READ -> DESCRIBE")
print("invalid_login=rejected schema_before_and_after=2_columns")
print("read_before=denied read_granted=1/access-check read_revoked=denied")

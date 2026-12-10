"""Compare a Flink SQL log with the fixed 40-row fixture."""
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sql_result import read_sql_table

rows = []
for offset, seq, digest in read_sql_table(Path(sys.argv[1]), ("_log_offset", "seq", "payload_digest")):
    if not (offset.isdecimal() and seq.isdecimal() and re.fullmatch(r"[a-fA-F0-9]{64}", digest)):
        sys.exit("Expected a numeric offset and event ID and one SHA-256 digest in every row")
    rows.append((int(offset), int(seq), digest.lower()))

if sorted(offset for offset, _, _ in rows) != list(range(40)):
    sys.exit(f"Expected offsets 0..39 exactly once, got {len(rows)} rows")
if sorted(seq for _, seq, _ in rows) != list(range(40)):
    sys.exit("Event IDs differ from fixture")
for offset, seq, actual in rows:
    payload = "".join(hashlib.sha256(f"{seq}:{i}".encode()).hexdigest() for i in range(64))
    if hashlib.sha256(payload.encode()).hexdigest() != actual:
        sys.exit(f"Payload digest mismatch at offset {offset}, event {seq}")
result = Path(sys.argv[1]).parent / "rows.json"
verified_rows = [list(row) for row in sorted(rows)]
if len(sys.argv) == 3 and verified_rows != json.loads(Path(sys.argv[2]).read_text()):
    sys.exit("Offset, event ID or digest differs from the healthy reader")
result.write_text(json.dumps(verified_rows) + "\n")
print(f"rows={len(rows)} offsets=0..39 event_ids=0..39 payload_digests_verified=40")

"""Compare a Flink SQL log with the fixed 40-row fixture."""
import hashlib
import json
import re
import sys
from pathlib import Path

rows = []
for line in Path(sys.argv[1]).read_text(errors="replace").splitlines():
    match = re.fullmatch(r"\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*([a-fA-F0-9]{64})\s*\|\s*", line)
    if match:
        offset, seq, digest = match.groups()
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
result.write_text(json.dumps(sorted(rows)) + "\n")
if len(sys.argv) == 3 and json.loads(result.read_text()) != json.loads(Path(sys.argv[2]).read_text()):
    sys.exit("Offset, event ID or digest differs from the healthy reader")
print(f"rows={len(rows)} offsets=0..39 event_ids=0..39 payload_digests_verified=40")

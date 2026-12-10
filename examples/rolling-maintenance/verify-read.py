"""Check all acknowledged probe IDs in a bounded SQL result."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sql_result import read_event_rows

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("result", type=Path)
parser.add_argument("last_id", type=int, choices=range(900, 904))
args = parser.parse_args()
rows = read_event_rows(args.result)
expected = [(str(i), f"step-{i}") for i in range(900, args.last_id + 1)]
if rows != expected:
    raise SystemExit(f"기대값 {expected}, 실제 {rows}")
print("PASS", ", ".join(event_id for event_id, _ in rows))

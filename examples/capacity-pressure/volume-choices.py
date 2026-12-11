"""Show the captured bucket placement and available space for the expansion decision."""
import argparse
import json
import sys
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("snapshot", type=Path)
parser.add_argument("--check", metavar="WORKER")
args = parser.parse_args()
sample = json.loads(args.snapshot.read_text())
rows = sample["servers"]
copies = [row for row in rows if row["bucket_replica"]]
if len(copies) != 2 or sample["leader"] not in [row["server_id"] for row in copies]:
    sys.exit("두 복제본과 리더가 있는 배치 2 표본을 확인하세요.")
print("worker  role  available_bytes")
for row in rows:
    role = "할당 없음"
    if row["bucket_replica"]:
        role = "리더" if row["server_id"] == sample["leader"] else "팔로워"
    print(f'{row["worker"]}  {role}  {row["available_bytes"]}')
if args.check is not None:
    least = min(row["available_bytes"] for row in copies)
    if not any(row["worker"] == args.check and row["available_bytes"] == least for row in copies):
        sys.exit("이 표본에서 복제본이 있고 가용 공간이 가장 적은 워커를 선택하세요.")

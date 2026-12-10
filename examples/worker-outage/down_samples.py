"""Read complete bucket observations between docker stop and docker start."""
from datetime import datetime
import json
from pathlib import Path
import sys


def down_samples(requests, timeline):
    events = {r["action"]: datetime.fromisoformat(r["utc"]) for r in requests
              if r["action"] in {"stop-returned", "start-request"}}
    if len(events) != 2:
        raise ValueError("중단 완료 또는 재시작 요청 시각이 없습니다. requests.jsonl을 확인하세요.")
    return [r for r in timeline if "isr" in r and
            events["stop-returned"] <= datetime.fromisoformat(r["start_utc"]) and
            datetime.fromisoformat(r["end_utc"]) <= events["start-request"]]


def read_records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


if __name__ == "__main__":
    out = Path(sys.argv[1])
    try:
        rows = down_samples(read_records(out / "requests.jsonl"),
                            read_records(out / "timeline.jsonl"))
    except (OSError, ValueError) as error:
        sys.exit(str(error))
    if not rows:
        sys.exit("중단 구간에 완료된 표본이 없습니다. timeline.jsonl을 확인하세요.")
    print("UTC (표본 종료)               Ready    리더  ISR")
    for row in rows:
        print(f'{row["end_utc"]}  {row["ready"]:7}  {row["leader"]}    {row["isr"]}')

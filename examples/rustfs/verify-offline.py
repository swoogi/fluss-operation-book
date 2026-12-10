"""Match a failed download and its network cause within one reader log event."""
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(errors="replace")
inventory = None
if len(sys.argv) > 2:
    inventory = Path(sys.argv[2]).read_text()
    header = re.search(r"^table=probe_archive-(\d+) bucket=(0)$", inventory, re.M)
    if not header:
        sys.exit("ops.probe_archive 버킷 0의 저장소 목록을 확인하세요.")
    table_id, bucket = header.groups()
    remote = re.search(r"^remote:\n(.*?)^local:$", inventory, re.M | re.S)
    if not remote:
        sys.exit("저장소 표본의 원격·로컬 목록 경계를 확인하세요.")
    keys = set(remote[1].splitlines())

events = re.split(r"(?m)(?=^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", text)
for event in events:
    lines = event.splitlines()
    if not lines or "Failed to download remote log segment file" not in lines[0]:
        continue
    for cause in lines:
        if not re.search(r"\brustfs-data:9000\b", cause) or not re.search(
                r"refused|timed out", cause, re.IGNORECASE):
            continue
        if inventory is not None:
            uri = re.search(r"getFileStatus on s3://fluss/([^\s:]+\.log)(?=:|\s|$)", cause)
            if not uri or uri[1] not in keys:
                continue
            prefix = f"remote-data/log/ops/probe_archive-{table_id}/{bucket}/"
            if not uri[1].startswith(prefix):
                continue
            segment = uri[1][len(prefix):].split("/")
            if len(segment) != 2:
                continue
            filename = "_".join(segment)
            expected = f"{filename} for table bucket TableBucket{{tableId={table_id}, bucket={bucket}}}"
            if "Failed to download remote log segment file " + expected not in lines[0]:
                continue
        print(lines[0].split(" - ", 1)[-1])
        print(cause.strip())
        sys.exit(0)
sys.exit("대상 원격 세그먼트와 rustfs-data:9000 연결 오류가 같은 예외에서 확인되지 않았습니다.")

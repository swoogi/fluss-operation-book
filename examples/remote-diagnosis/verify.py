"""Reconcile saved results from the same Fluss table and bucket."""
import json
from pathlib import Path
import re
import subprocess
import sys

out = Path(sys.argv[1])
boundary = json.loads((out / "boundary.json").read_text())
uids = set()


def read(phase, window):
    result = json.loads((out / f"{phase}-{window}" / "result.json").read_text())
    uid = result["pod_uid"]
    if not uid or uid in uids:
        sys.exit("전용 reader Pod UID가 중복되거나 비어 있습니다.")
    uids.add(uid)
    return result


def require(condition, message):
    if not condition:
        sys.exit(message)


base = read("before", "baseline")
rows = base["rows"]
split = boundary["offset"]
require(base["exit_code"] == 0 and base["result"] == "baseline"
        and base["timestamp_ms"] == boundary["timestamp_ms"]
        and base["local_start"] == split and rows == boundary["rows"],
        "기준 조회와 저장한 경계가 다릅니다.")
require(0 < split < 40 and [offset for offset, _ in rows] == list(range(40))
        and sorted(seq for _, seq in rows) == list(range(40)), "기준 데이터 불일치")
for phase in ("before", "incident", "after"):
    for window in ("history", "recent"):
        result = read(phase, window)
        if phase == "incident" and window == "history":
            require(result["result"] == "download_error" and result["rows"] == [],
                    "과거 구간의 SQL 실패와 반환 행 수를 확인하세요.")
            checker = Path(__file__).resolve().parents[1] / "rustfs/verify-offline.py"
            evidence = subprocess.run([sys.executable, str(checker),
                                       str(out / "incident-history/download-error.txt"),
                                       str(out / "storage.txt")], capture_output=True, text=True)
            require(evidence.returncode == 0, evidence.stderr.strip())
        else:
            expected = rows[:split] if window == "history" else rows[split:]
            require(result["result"] == "read" and result["exit_code"] == 0
                    and result["rows"] == expected, f"{phase}-{window}: 행 불일치")
        print(phase, window, result["result"], len(result["rows"]))
print("independent reader pods", len(uids))

for phase in ("incident", "restored"):
    route = (out / f"route-{phase}.txt").read_text()
    endpoints = dict(re.findall(r"^(rustfs(?:-data)?) ready=(\S+)$", route, re.M))
    management = endpoints.get("rustfs")
    data = endpoints.get("rustfs-data")
    require(management and management != "none", f"{phase}: 관리 경로 주소 없음")
    if phase == "incident":
        require(data == "none", "incident: 데이터 경로에 준비된 주소가 남아 있습니다.")
    else:
        require(data and set(data.split(",")) == set(management.split(",")),
                "restored: 두 경로의 준비된 주소가 다릅니다.")
    require(re.search(r"^.*\sfluss/\s*$", route, re.M),
            f"{phase}: 관리 경로의 버킷 목록 확인 필요")
    print(phase, "management", management, "data", data, "bucket fluss/")

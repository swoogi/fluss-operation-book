"""Verify the SQL rows and the surviving and replaced volumes in saved observations."""
import argparse
import json
from pathlib import Path
import re
import sys
from lab import CLAIM, POD, replacement_bound

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sql_result import read_event_rows


def require(ok, msg):
    if not ok:
        raise SystemExit(msg)


def snap(path):
    return json.loads(path.read_text())


p = argparse.ArgumentParser(description=__doc__)
p.add_argument("directory", type=Path)
args = p.parse_args()
out = args.directory
before, down, lost, after = [snap(out / f"{phase}.json") for phase in
                             ("before", "down", "lost", "after")]
target, = [int(sid) for sid, pod in before["servers"].items() if pod == POD]
assigned = set(before["assigned"])
require(len(assigned) == 3 and len({p["node"] for p in before["pods"].values()}) == 3,
        "세 워커·복제 계수 3 확인")
require(before["servers"] == after["servers"] and before["table_id"] == after["table_id"],
        "복구 전후 서버 등록·테이블 ID 확인")
for phase, state, isr in [("before", before, assigned), ("down", down, assigned-{target}),
                          ("lost", lost, assigned-{target}), ("after", after, assigned)]:
    require(set(state["isr"]) == isr and set(state["assigned"]) == assigned
            and state["leader"] in isr, phase + ": 리더·할당·ISR 확인")
    print(phase, "leader", state["leader"], "isr", sorted(isr))
require(CLAIM not in lost["claims"] and down["claims"][CLAIM] == before["claims"][CLAIM],
        "분리와 볼륨 삭제 관찰 확인")
require(replacement_bound(before, after), "복구 Pod의 data 마운트와 새 PVC·PV의 UID 연결 확인")
for claim, old in before["claims"].items():
    new = after["claims"][claim]
    require(new["phase"] == "Bound" and new["pv_claim_uid"] == new["uid"],
            claim + ": PV 바인딩 확인")
    for k in ("uid", "pv_uid", "pv"):
        require((old[k] != new[k]) == (claim == CLAIM), claim + ": " + k)
require("regular_files_before_start=0" in (out / "new-volume.txt").read_text(),
        "서버 기동 전 빈 볼륨 기록 확인")
table_id = int(before["table_id"])
bucket_dir = f"/tmp/fluss/data/ops/volume_events-{table_id}/log-0"
log_path = re.compile(re.escape(bucket_dir) + r"/[0-9]+\.log")
file_sizes = {}
for filename in ("files-before.txt", "files-after.txt"):
    sizes = {}
    for line in (out / filename).read_text().splitlines():
        size, path = line.split()
        require(log_path.fullmatch(path) and path not in sizes and size.isdecimal(),
                f"{filename}: 대상 테이블·버킷 로그의 크기와 경로 확인")
        sizes[path] = int(size)
    require(any(sizes.values()), filename + ": 데이터가 있는 로그 확인")
    file_sizes[filename] = sizes


def segment_sets(filename, pods):
    recordings = {}
    current = None
    for line in (out / filename).read_text().splitlines():
        if line.startswith("tablet-server-"):
            require(line not in recordings, filename + ": 서버 중복")
            current = line
            recordings[current] = {}
        else:
            fields = line.split()
            # First-edition records contain only digest and path.
            if len(fields) == 2:
                size = None
                digest, path = fields
            else:
                size, digest, path = fields
                require(size.isdecimal(), filename + ": 세그먼트 크기 확인")
                size = int(size)
            require(current is not None and re.fullmatch(r"[0-9a-f]{64}", digest),
                    filename + ": sha256sum 출력 확인")
            require(log_path.fullmatch(path) and path not in recordings[current],
                    filename + ": 대상 테이블·버킷의 고유한 로그 경로 확인")
            recordings[current][path] = (digest, size)
    require(set(recordings) == set(pods) and all(recordings.values()),
            filename + ": 조회한 서버와 파일 확인")
    return recordings


down_segments = segment_sets("segments-down.txt", ["tablet-server-0", "tablet-server-1"])
after_segments = segment_sets("segments-after.txt", after["pods"])
reference = down_segments["tablet-server-0"]
require(all(s == reference for s in [*down_segments.values(), *after_segments.values()]),
        "쓰기 1202 이후의 복구 전·후 세그먼트 내용 확인")
require(set(reference) == set(file_sizes["files-after.txt"]), "복구 파일 크기·해시 목록 불일치")
for path, (_, size) in reference.items():
    if size is not None:
        require(size == file_sizes["files-after.txt"][path], "복구 세그먼트 크기 불일치")
print("PASS: surviving segments and replacement segments match")
for last in (1201, 1202, 1203):
    write = (out / f"write-{last}.txt").read_text()
    require("Complete execution of the SQL update statement." in write and
            "[ERROR]" not in write, f"{last}: 쓰기 완료 응답 확인")
    rows = read_event_rows(out / f"read-{last}.txt")
    require(rows == [(str(i), f"step-{i}") for i in range(1201, last+1)],
            f"{last}: 누락·중복·내용 확인")
    print(last, "read", ", ".join(row[0] for row in rows))
print("PASS: target PVC/PV replaced, other volumes retained, all ISR and rows restored")

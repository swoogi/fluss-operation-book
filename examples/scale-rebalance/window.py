"""Record phase boundaries and summarize probe calls by their start time (UTC)."""
import argparse
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import subprocess

from probe_events import read_probe_events

PHASES = ("expand-start", "registered", "rebalance-request", "completed")


def mark(out, phase):
    path = out / "phases.tsv"
    lines = path.read_text().splitlines() if path.exists() else []
    previous = [line.split("\t")[0] for line in lines]
    if previous + [phase] != list(PHASES[:len(previous) + 1]):
        raise SystemExit(f"기존 단계와 실행 순서를 확인하세요: {previous}")
    ctx = (out / "kube-context").read_text().strip()
    kube = ["kubectl", "--context", ctx, "-n", "fluss-scale", "--request-timeout=10s"]
    uid = subprocess.check_output(kube + ["get", "ns", "fluss-scale", "-o",
                                          "jsonpath={.metadata.uid}"], text=True)
    if not uid or uid != (out / "namespace-uid").read_text().strip():
        raise SystemExit("실행 기록과 네임스페이스 UID가 다릅니다.")
    ms = int(subprocess.check_output(kube + ["exec", "flink-client", "--",
                                             "date", "-u", "+%s%3N"], text=True))
    with path.open("a") as f:
        print(phase, ms, sep="\t", file=f)


def server_window(out):
    status = (out / "status.txt").read_text()
    job = re.search(r"^rebalance_id=([\w-]+) status=COMPLETED$", status, re.M)
    if not job:
        raise ValueError("COMPLETED 작업 ID가 없습니다.")
    lines = (out / "coordinator-server-0.log").read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if f"Build cluster model for rebalance id {job[1]}" in line)
    end = next(i for i in range(start, len(lines))
               if f"Rebalance task {job[1]} in progress: 0 tasks pending" in lines[i])
    first = next(i for i in range(start, end) if "Try to processing bucket reassignment" in lines[i])
    # The unmodified chapter 8 Coordinator container logs in UTC.
    def ms(line):
        stamp = datetime.strptime(line[:23], "%Y-%m-%d %H:%M:%S,%f")
        return int(round(stamp.replace(tzinfo=timezone.utc).timestamp() * 1000))
    return ms(lines[first]), ms(lines[end])


def summarize(rows, seen, start, end):
    calls = [r for r in rows if start <= int(r["start_ms"]) < end]
    writes = [r for r in calls if r["op"] == "write"]
    polls = [r for r in calls if r["op"] == "poll"]
    delivered = [r for r in calls if r["op"] == "row" and int(r["id"]) >= 810000]

    def stats(values):
        if not values:
            return None
        values.sort()
        return {"p95": values[math.ceil(len(values) * 0.95) - 1], "max": values[-1]}
    def max_start_gap(events):
        times = sorted(int(row["start_ms"]) for row in events)
        return max((b - a for a, b in zip(times, times[1:])), default=None)

    return {
        "start_ms": start, "end_ms": end, "writes": len(writes), "polls": len(polls),
        "write_errors": sum(r["status"] == "error" for r in writes),
        "write_timeouts": sum(r["status"] == "timeout" for r in writes),
        "poll_errors": sum(r["status"] == "error" for r in polls),
        "probe_rows": len(delivered),
        "row_buckets": sorted({int(r["bucket"]) for r in delivered}),
        "max_write_start_gap_ms": max_start_gap(writes),
        "max_poll_start_gap_ms": max_start_gap(polls),
        "empty_polls": sum(r["status"] == "empty" for r in polls),
        "ack_ms": stats([float(r["elapsed_ms"]) for r in writes if r["status"] == "ok"]),
        "poll_ms": stats([float(r["elapsed_ms"]) for r in polls]),
        "write_to_read_ms": stats([seen[r["id"]] - int(r["start_ms"]) for r in writes if r["id"] in seen]),
    }


def report(out):
    exit_code = out / "probe-exit-code"
    if exit_code.exists() and exit_code.read_text().strip() != "0":
        raise SystemExit("관측 프로세스가 정상 종료되지 않았습니다. 부분 표본을 보존하세요.")
    phases = {key: int(val) for key, val in csv.reader((out/"phases.tsv").read_text().splitlines(), delimiter="\t")}
    if list(phases) != list(PHASES) or list(phases.values()) != sorted(phases.values()):
        raise ValueError("네 단계의 시각과 순서를 확인하세요.")
    rows = list(read_probe_events(out / "probe.tsv"))
    seen = {}
    for r in rows:
        if r["op"] == "row":
            seen.setdefault(r["id"], int(r["end_ms"]))
    first = min(int(r["start_ms"]) for r in rows)
    last = max(int(r["end_ms"]) for r in rows) + 1
    a, b, c, d = phases.values()
    m, n = server_window(out)
    if not (first <= a-5000 < a < b < c <= m < n <= d < last):
        raise ValueError("기준 5초·작업 시각·완료 후 표본의 범위를 확인하세요.")
    windows = {"all": (first, last), "baseline_5s": (a-5000, a), "expand": (a,b),
               "registered": (b,c), "rebalance_command": (c,d), "after": (d,last),
               "server_move": (m,n)}
    result = {name: summarize(rows, seen, lo, hi) for name, (lo, hi) in windows.items()}
    # A request may start just before the first reassignment and finish during the move.
    overlap = [r for r in rows if int(r["start_ms"]) < n and int(r["end_ms"]) >= m]
    result["server_move"]["overlapping_writes"] = [int(r["id"]) for r in overlap if r["op"] == "write"]
    result["server_move"]["overlapping_polls"] = sum(r["op"] == "poll" for r in overlap)
    print(json.dumps(result, indent=2))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("out", type=Path)
sub = parser.add_subparsers(dest="action", required=True)
sub.add_parser("mark").add_argument("phase", choices=PHASES)
sub.add_parser("report")
args = parser.parse_args()
if args.action == "mark":
    mark(args.out, args.phase)
else:
    report(args.out)

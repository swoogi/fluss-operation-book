"""Recheck the SQL failures from the publication review without changing the kind records."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "examples/scale-rebalance"))
sys.path.insert(0, str(ROOT / "examples/worker-outage"))
from lab import checked_rows
from session import job_status, submitted_id
from probe_events import read_probe_events


def verify_saved(chapter, files, label, changed_file=None, replacement=None):
    """Run the chapter's real file-based checker against an isolated copy."""
    with TemporaryDirectory() as tmp:
        copy = Path(tmp) / "run"
        shutil.copytree(files, copy)
        if changed_file:
            (copy / changed_file).write_text(replacement)
        checker = ROOT / "examples" / chapter / "verify.py"
        result = subprocess.run([sys.executable, checker, copy], capture_output=True, text=True)
        if bool(result.returncode) != bool(changed_file):
            raise RuntimeError(f"{label}: {result.returncode}\n{result.stdout}{result.stderr}")
        print(label, "exit", result.returncode)


def must_reject(label, function, *args):
    try:
        function(*args)
    except (SystemExit, ValueError) as error:
        print(label, "rejected", str(error))
    else:
        raise RuntimeError(label + ": accepted invalid SQL output")


def from_first_row(output, event_id):
    row = re.search(rf"(?m)^\| *{event_id} *\|", output)
    if not row:
        raise ValueError(f"Cannot find event {event_id} in SQL output")
    return output[row.start():]


six = HERE / "ch06"
verify_saved("steady-state", six, "6 complete")
verify_saved("steady-state", six, "6 missing header", "read.log",
             from_first_row((six / "read.log").read_text(), 601))

controlled = [part for part in re.split(r"(?m)(?=^Flink SQL> )", (HERE / "controlled-results.txt").read_text())
              if re.search(r"(?m)^\|", part)]
config_conflict, status_conflict = controlled
seven = ROOT / "test-results/issue-1-middle/ch7"
verify_saved("config-change", seven, "7 complete")
verify_saved("config-change", seven, "7 conflicting values", "pending-sql.log", config_conflict)
verify_saved("config-change", seven, "7 missing footer", "restored-sql.log",
             (seven / "restored-sql.log").read_text().partition("1 row in set")[0])

eight = ROOT / "test-results/scale-rebalance/2026-12-10-kind-paste"
submission = (eight / "rebalance.txt").read_text()
status = (eight / "status.txt").read_text()
job = submitted_id(submission)
if job_status(status, job) != "COMPLETED":
    raise RuntimeError("8: completed kind task expected")
print("8 complete", job)
must_reject("8 incomplete submission", submitted_id, submission.partition("1 row in set")[0])
must_reject("8 incomplete status", job_status, status.partition("1 row in set")[0], job)
must_reject("8 wrong ID", job_status, status, "other-job")
must_reject("8 conflicting states", job_status, status_conflict, "job-a")

def inspect_ledger(path):
    return sum(1 for _ in read_probe_events(path))


must_reject("8 diagnostic in ledger", inspect_ledger, HERE / "probe-diagnostics/first-probe.tsv")
if inspect_ledger(ROOT / "test-results/issue-1-middle/ch8/probe.tsv") == 0:
    raise RuntimeError("8: empty legacy ledger")

ten = HERE / "ch10"
requests = (ROOT / "test-results/issue-1/late/ch10/requests.jsonl").read_text()
ledger = [json.loads(line) for line in requests.splitlines()]
normal = (ten / "valid.txt").read_text()
if checked_rows(normal, ledger, "read-down") != {1001: 1}:
    raise RuntimeError("10: expected one confirmed row")
print("10 complete", 1001)
must_reject("10 wrong column", checked_rows, (ten / "wrong.txt").read_text(), ledger, "read-down")
must_reject("10 missing header", checked_rows, from_first_row(normal, 1001), ledger, "read-down")

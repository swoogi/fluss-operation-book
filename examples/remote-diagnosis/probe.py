"""Run a bounded Flink query in a new Pod and compare offsets and event IDs."""
import argparse
import fcntl
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

base = Path(__file__).resolve().parent
shared = base.parent / "rustfs"
sys.path.insert(0, str(base.parent))
from sql_result import read_sql_table
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("run_dir", type=Path)
p.add_argument("phase", choices=["before", "incident", "after"])
p.add_argument("window", choices=["baseline", "history", "recent"])
p.add_argument("--retry", action="store_true", help="복구 후 실패한 조회 하나를 보존하고 다시 실행")
a = p.parse_args()
out = a.run_dir
ctx = (out / "kube-context").read_text().strip()
k = ["kubectl", "--context", ctx, "-n", "fluss-remote"]
uid = subprocess.check_output(k + ["get", "ns", "fluss-remote", "-o",
                                  "jsonpath={.metadata.uid}"], timeout=15, text=True)
if not uid or uid != (out / "namespace-uid").read_text().strip():
    sys.exit("기록된 네임스페이스 UID를 확인하세요.")
if a.window == "baseline" and a.phase != "before":
    sys.exit("baseline은 장애 주입 전에만 실행하세요.")
boundary_path = out / "boundary.json"
sql = (base.parent / "steady-state/sql/connect.sql").read_text()
sql += "\nSET 'restart-strategy.type' = 'none';\n"
query = (base / "sql" / (a.window + ".sql")).read_text()
if a.window != "baseline":
    boundary = json.loads(boundary_path.read_text())
    query = query.replace("BOUNDARY_MS", str(boundary["timestamp_ms"]))
sql += query
directory = out / (a.phase + "-" + a.window)
# A single reader owns this phase even when two terminals request a retry.
lock = (out / ("." + directory.name + ".lock")).open("a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit("같은 구간의 reader가 이미 실행 중입니다.")
if a.retry:
    if a.phase != "after" or not directory.is_dir() or (directory / "result.json").exists():
        sys.exit("--retry는 복구 후 미완료 조회에만 사용하세요.")
    archive = directory.with_name(f"{directory.name}.failed-{uuid.uuid4().hex[:12]}")
    directory.rename(archive)
    print("이전 시도 보존:", archive, flush=True)
elif directory.exists():
    sys.exit(f"{directory}: 기존 표본이 있습니다. 실패한 복구 조회는 --retry로 다시 실행하세요.")
directory.mkdir()
(directory / "query.sql").write_text(sql)
pod = "diag-" + a.window + "-" + uuid.uuid4().hex[:8]
image = os.environ.get("REMOTE_SQL_IMAGE", "fluss-ops/remote-sql:2.3.0-fluss-1.0.0")
def kubectl(*args, **kw):
    if not kw.get("capture_output"):
        kw["stderr"] = subprocess.PIPE
    try:
        return subprocess.run(k + list(args), check=True, timeout=kw.pop("timeout", 30),
                              text=True, **kw)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        details = error.stderr or str(error)
        if isinstance(details, bytes):
            details = details.decode(errors="replace")
        with (directory / "kubectl-errors.txt").open("a") as failures:
            print("kubectl", *args[:3], details.strip(), sep=" ", file=failures)
        print(details.strip(), file=sys.stderr)
        raise
(directory / "reader-name").write_text(pod + "\n")
kubectl("run", pod, "--image=" + image, "--image-pull-policy=IfNotPresent",
        "--restart=Never", "--command", "--", "sleep", "infinity")
try:
    kubectl("wait", "--for=condition=Ready", "pod/" + pod, "--timeout=150s", timeout=160)
    pod_uid = kubectl("get", "pod", pod, "-o", "jsonpath={.metadata.uid}",
                      capture_output=True).stdout
    kubectl("exec", pod, "--", "mkdir", "-p", "/tmp/probe-hadoop")
    kubectl("exec", "-i", pod, "--", "sh", "-c", "cat > /tmp/probe-hadoop/core-site.xml",
            input=(shared / "reader-core-site.xml").read_text())
    kubectl("exec", pod, "--", "sed", "-i", "s/^appender.file.append = false/appender.file.append = true/",
            "/opt/flink/conf/log4j-cli.properties")
    args = k + ["exec", "-i", pod, "--", "timeout", "--kill-after=5s", "100s",
                "env", "HADOOP_CONF_DIR=/tmp/probe-hadoop", "/opt/flink/bin/sql-client.sh",
                "-f", "/dev/stdin"]
    start = datetime.now(timezone.utc).isoformat(timespec="seconds")
    expected_error = a.phase == "incident" and a.window == "history"
    sql_log = directory / "sql.log"
    with (directory / "query.sql").open() as src, sql_log.open("w") as log:
        with subprocess.Popen(args, stdin=src, stdout=log, stderr=subprocess.STDOUT) as proc:
            stop = time.monotonic() + 112
            while expected_error and proc.poll() is None and time.monotonic() < stop:
                fetch = subprocess.run(k + ["exec", pod, "--", "sh", "-c",
                    "tail -q -c 4194304 /opt/flink/log/*.log 2>/dev/null"],
                    timeout=12, capture_output=True, text=True)
                worker_log = directory / "worker.log"
                worker_log.write_text(fetch.stdout)
                evidence = subprocess.run([sys.executable, str(shared / "verify-offline.py"),
                                          str(worker_log), str(out / "storage.txt")],
                                          text=True, capture_output=True)
                if evidence.returncode == 0:
                    (directory / "download-error.txt").write_text(evidence.stdout)
                    subprocess.run(k + ["exec", pod, "--", "pkill", "-TERM", "-x", "java"],
                                   timeout=12, capture_output=True)
                    break
                time.sleep(2)
            try:
                rc = proc.wait(timeout=max(1, stop - time.monotonic()))
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
    end = datetime.now(timezone.utc).isoformat(timespec="seconds")
    text = sql_log.read_text()
    status = {"pod_uid": pod_uid, "start_utc": start, "end_utc": end, "exit_code": rc}
    if expected_error:
        returned = [line for line in text.splitlines() if line.lstrip().startswith("|")
                    and not re.fullmatch(r"\|\s*_log_offset\s*\|\s*seq\s*\|", line.strip())]
        if not (directory / "download-error.txt").exists() or returned:
            sys.exit("원격 다운로드 실패와 데이터 endpoint 오류를 같은 예외에서 확인하세요.")
        status.update(result="download_error", rows=[])
    elif rc or "[ERROR]" in text or "Exception in thread" in text:
        sys.exit("SQL 실패: " + str(sql_log))
    elif a.window == "baseline":
        rows = read_sql_table(sql_log, ("_log_offset", "seq", "committed"))
        keys = [(int(off), int(seq)) for off, seq, _ in rows]
        if [off for off, _ in keys] != list(range(40)) or sorted(seq for _, seq in keys) != list(range(40)):
            sys.exit("기준 표본의 offset/이벤트 ID 40개를 확인하세요: " + str(sql_log))
        snapshot = (out / "storage.txt").read_text()
        local = snapshot.split("local:\n")[1]
        offsets = [int(n) for n in re.findall(r"/(\d+)\.log$", local, re.M)]
        first = min(offsets)
        if not 0 < first < len(rows) or rows[first][2] == rows[first - 1][2]:
            sys.exit("현재 로컬 시작 offset이 독립된 커밋 시각인지 확인하세요.")
        boundary_ms = int(datetime.fromisoformat(rows[first][2]).replace(tzinfo=timezone.utc).timestamp() * 1000 + 0.5)
        boundary_path.write_text(json.dumps({"offset": first, "timestamp_ms": boundary_ms,
                                             "rows": keys}, indent=2) + "\n")
        status.update(result="baseline", local_start=first, timestamp_ms=boundary_ms, rows=keys)
    else:
        rows = [[int(x), int(y)] for x, y in read_sql_table(sql_log, ("_log_offset", "seq"))]
        expected = [r for r in boundary["rows"]
                    if (r[0] < boundary["offset"]) == (a.window == "history")]
        if rows != expected:
            sys.exit(f"범위 불일치: expected={expected} observed={rows}")
        status.update(result="read", rows=rows)
    pending = directory / "result.tmp"
    pending.write_text(json.dumps(status, indent=2) + "\n")
    pending.replace(directory / "result.json")
    print(json.dumps(status))
finally:
    kubectl("delete", "pod", pod, "--grace-period=1", "--timeout=60s", timeout=70)

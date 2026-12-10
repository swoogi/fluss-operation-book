"""Run one bounded Flink SQL Client and record its end-to-end wall time."""
import argparse
import pathlib
import re
import subprocess
import sys
import time


def run_session(kubectl, sql, seconds):
    start = time.monotonic()
    sql_timeout = min(150, max(1, int(seconds) - 5))
    command = ["exec", "-i", "flink-client", "--", "timeout", "--kill-after=5s",
               f"{sql_timeout}s", "/opt/flink/bin/sql-client.sh", "-f", "/dev/stdin"]
    try:
        result = subprocess.run(
            kubectl + command,
            text=True, input=sql, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=seconds)
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout or b""
        print(partial.decode(errors="replace"), end="", flush=True)
        sys.exit("SQL 조회·실행 기한을 넘겼습니다. 출력과 서버 로그를 보존하세요.")
    print(result.stdout, end="")
    print(f"elapsed_s={time.monotonic() - start:.2f}", flush=True)
    if result.returncode or "[ERROR]" in result.stdout:
        sys.exit("SQL Client 실행 실패. 위의 출력과 종료 상태를 확인하세요.")
    return result.stdout


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", type=pathlib.Path)
parser.add_argument("action", choices=[
    "create", "write-before", "write-registered", "write-after", "read",
    "rebalance", "status", "wait-status",
])
parser.add_argument("rebalance_id", nargs="?")
args = parser.parse_args()
deadline = time.monotonic() + 300
base = pathlib.Path(__file__).resolve().parent
ctx = (args.directory / "kube-context").read_text().strip()
uid = (args.directory / "namespace-uid").read_text().strip()
k = ["kubectl", "--context", ctx, "-n", "fluss-scale"]
current = subprocess.check_output(
    k + ["get", "ns", "fluss-scale", "-o", "jsonpath={.metadata.uid}"],
    timeout=20, text=True)
if not uid or current != uid:
    sys.exit("실행 기록과 네임스페이스 UID를 확인하세요.")
sql = (base.parent / "steady-state/sql/connect.sql").read_text()
sql += "\nSET 'table.display.max-column-width' = '150';\n"
if args.action == "wait-status":
    submitted = (args.directory / "rebalance.txt").read_text()
    rows = re.findall(r"^\|[ \t]*([A-Za-z0-9_:-]+)[ \t]*\|$", submitted, re.M)
    ids = [value for value in rows if value != "result"]
    if len(ids) != 1:
        sys.exit("rebalance.txt에서 작업 ID 결과 행을 정확히 하나 확인해야 합니다.")
    if args.rebalance_id is not None and args.rebalance_id != ids[0]:
        sys.exit("입력한 ID가 이번 rebalance 결과 행의 ID와 다릅니다.")
    args.rebalance_id = ids[0]

if args.action in {"status", "wait-status"}:
    if not re.fullmatch(r"[A-Za-z0-9_:-]+", args.rebalance_id or ""):
        parser.error("status에 실제 rebalance ID를 지정하세요.")
    sql += f"CALL lab.sys.list_rebalance('{args.rebalance_id}');\n"
else:
    if args.rebalance_id:
        parser.error("ID는 status 또는 wait-status에서 지정하세요.")
    sql += (base / "sql" / f"{args.action}.sql").read_text()

if args.action not in {"status", "wait-status"}:
    run_session(k, sql, 175)
    sys.exit(0)

while (remaining := deadline - time.monotonic()) > 0:
    output = run_session(k, sql, min(175, remaining))
    if time.monotonic() > deadline:
        break
    row = re.search(r"^\|\s*" + re.escape(args.rebalance_id)
                    + r"\s*\|\s*([A-Z_]+)\s*\|", output, re.M)
    if not row:
        sys.exit("이 ID의 상태 행이 없습니다. rebalance 결과 행의 ID를 대조하세요.")
    status = row.group(1)
    print(f"rebalance_id={args.rebalance_id} status={status}", flush=True)
    if status == "COMPLETED":
        sys.exit(0)
    if status not in {"NOT_STARTED", "REBALANCING"}:
        sys.exit("재배치가 완료되지 않았습니다. 마지막 상태와 서버 로그를 보존하세요.")
    if args.action == "status":
        sys.exit(0)
    time.sleep(min(2, max(0, deadline - time.monotonic())))
sys.exit("5분 안에 같은 ID의 COMPLETED를 확인하지 못했습니다.")

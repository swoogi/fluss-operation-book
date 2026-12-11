"""Stop the verified kind worker, probe the client, then restart the same worker."""
import argparse
import json
import signal
import sys
import subprocess
import threading
import time
from lab import Lab, command, now
from observe import sample


def fresh_read(lab, name):
    # A read is repeatable. Retain previous stdout, including failed sessions.
    label = name
    seq = 1
    while (lab.out / (label + ".txt")).exists():
        seq += 1
        label = f"{name}-{seq}"
    return lab.read(label, "restored")


def finish_restored(lab, ledger):
    confirmed = {row["event_id"] for row in ledger if row.get("event_id") and row.get("confirmed")}
    attempted_1006 = any(row.get("event_id") == 1006 and row.get("action") == "start" for row in ledger)
    if 1004 not in confirmed and not attempted_1006 and not (lab.out / "write-1006.txt").exists():
        if not fresh_read(lab, "read-restored-check"):
            raise RuntimeError("1004 대조용 조회 실패: 서버와 클라이언트 로그 확인")
        if not lab.write(1006, "restored_retry"):
            raise RuntimeError("새 복구 확인 요청 1006 미확정: 요청·서버 로그 보존")
    if not fresh_read(lab, "read-final"):
        raise RuntimeError("최종 조회 실패: 출력 보존 후 조회 재개 가능")


def restart_worker(lab, cid):
    # A full log disk must not prevent the already identified worker from starting.
    def log_event(action):
        try:
            lab.event(action=action)
        except OSError as error:
            print(f"{action} 기록 실패: {error}", file=sys.stderr)
            return error

    original_error = sys.exc_info()[1]
    first_error = log_event("start-request")
    command(["docker", "start", cid], timeout=45)
    last_error = log_event("start-returned")
    if original_error is None and (first_error or last_error):
        raise first_error or last_error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--restore-only", action="store_true")
    mode.add_argument("--finish-restored", action="store_true")
    args = parser.parse_args()
    lab = Lab(args.directory)
    target = json.loads((lab.out / "target.json").read_text())
    cid = target["target_container"]
    obj = lab.container(cid)
    if obj["Name"][1:] != target["target_worker"] or obj["Id"] != cid:
        raise ValueError("저장한 워커와 현재 컨테이너가 다릅니다")
    if args.restore_only:
        print(command(["docker", "start", cid], timeout=45))
        return
    if args.finish_restored:
        journal = lab.out / "requests.jsonl"
        ledger = [json.loads(line) for line in journal.read_text().splitlines()] if journal.is_file() else []
        attempted = any(row.get("action") == "start" and row.get("event_id") == 1004 for row in ledger)
        if not attempted or not (lab.out / "write-1004.txt").is_file():
            raise ValueError(
                "1004 시작 기록 또는 write-1004.txt가 없습니다. "
                "워커 상태와 요청 장부를 확인하세요."
            )
        latest = sample(lab, target)
        if (not obj["State"]["Running"] or latest["ready"] != "True"
                or set(latest["isr"]) != set(target["replicas"])):
            raise ValueError("먼저 워커 복귀 및 전체 ISR을 확인하세요")
        lab.event(action="resume-restored", sample=latest)
        finish_restored(lab, ledger)
        return
    before = sample(lab, target)
    if (not obj["State"]["Running"] or before["ready"] != "True"
            or before["leader"] != target["leader"]
            or set(before["isr"]) != set(target["replicas"])):
        raise ValueError("기준 표본 이후 리더·ISR·노드 상태가 바뀌었습니다")
    pods = json.loads(command(lab.k + ["get", "pods", "-o", "json"]))["items"]
    live_hosts = {pod["metadata"]["name"]: pod["spec"]["nodeName"] for pod in pods}
    if live_hosts != target["pods"]:
        raise ValueError("기준 표본 이후 Pod 배치가 바뀌었습니다")
    end = threading.Event()
    down = threading.Event()
    recovered = threading.Event()
    node_down = threading.Event()
    stopped = target["leader"]
    replicas = set(target["replicas"])
    def sampler(log):
        while not end.is_set():
            try:
                record = sample(lab, target)
            except (ValueError, subprocess.SubprocessError, KeyError) as error:
                record = {"end_utc": now(), "error": str(error)}
            print(json.dumps(record), file=log, flush=True)
            if record.get("ready") in ("False", "Unknown"):
                node_down.set()
            if "isr" in record:
                members = set(record["isr"])
                if members == replicas - {stopped} and record["leader"] in members:
                    down.set()
                if down.is_set() and members == replicas and record["ready"] == "True":
                    recovered.set()
            end.wait(2)
    def interrupt(signum, frame):
        raise KeyboardInterrupt("종료 요청: 워커 복구")
    signal.signal(signal.SIGTERM, interrupt)
    with (lab.out / "timeline.jsonl").open("x") as log:
        print(json.dumps(before), file=log, flush=True)
        observer = threading.Thread(target=sampler, args=(log,), daemon=True)
        observer.start()
        try:
            try:
                lab.event(action="stop-request")
                command(["docker", "stop", "--time", "0", cid], timeout=40)
                stopped_at = time.monotonic()
                lab.event(action="stop-returned")
                # A tight client deadline makes the ambiguous-ack branch reproducible.
                lab.write(1002, "short", seconds=8)
                # Always make a query while the worker is still stopped.
                read_ok = lab.read("read-down", "down", seconds=40)
                write_ok = lab.write(1003, "down", seconds=40)
                if not read_ok:
                    read_ok = lab.read("read-down-retry", "down", seconds=35)
                if not write_ok:
                    write_ok = lab.write(1005, "down_retry", seconds=35)
                if not (down.wait(15) and read_ok and write_ok):
                    raise RuntimeError("워커 중단 구간에 ISR 2 또는 SQL 성공 판정 미도달")
                node_down.wait(max(0, 75 - (time.monotonic() - stopped_at)))
            finally:
                restart_worker(lab, cid)
            if not recovered.wait(150):
                raise RuntimeError("150초 내 Node Ready=True·ISR 3 회복 실패")
            if not (lab.write(1004, "restored") and lab.read("read-final", "restored")):
                raise RuntimeError("복귀 후 SQL 실패: 원래 ID를 재전송하지 말고 예제의 복구 후 대조 절차를 확인하세요")
        finally:
            end.set()
            observer.join(45)


if __name__ == "__main__":
    main()

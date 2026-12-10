"""Bound commands to the recorded cluster and record client requests on the host."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import time

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent))
from sql_result import parse_sql_table

NS = "fluss-outage"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def command(args, **kwargs):
    return subprocess.check_output(args, text=True, timeout=kwargs.pop("timeout", 20),
                                   **kwargs)


def checked_rows(output, requests, label):
    """Reconcile a completed read against the writes known when it started."""
    attempted = {}
    confirmed = set()
    for request in requests:
        if request.get("label") == label and request["action"] == "start":
            break
        event_id = request.get("event_id")
        if event_id is not None and request["action"] == "start":
            attempted[event_id] = request["phase"]
        if event_id is not None and request.get("confirmed"):
            confirmed.add(event_id)
    else:
        raise ValueError(f"{label}: 조회 시작 기록 없음")
    try:
        rows = parse_sql_table(output, ("event_id", "note"), label)
    except SystemExit as error:
        raise ValueError(str(error)) from error
    if any(not event_id.isdecimal() for event_id, _ in rows):
        raise ValueError(f"{label}: 숫자 이벤트 ID가 필요합니다")
    counts = Counter(int(event_id) for event_id, _ in rows)
    if confirmed - counts.keys() or counts.keys() - attempted.keys():
        raise ValueError(f"{label}: 누락된 완료 ID 또는 시도하지 않은 ID")
    if any(counts[int(event_id)] != 1 or attempted[int(event_id)] != note.strip()
           for event_id, note in rows):
        raise ValueError(f"{label}: ID 중복 또는 내용 불일치")
    return counts


class Lab:
    def __init__(self, directory):
        self.out = Path(directory)
        self.ctx = (self.out / "kube-context").read_text().strip()
        self.k = ["kubectl", "--kubeconfig", str(self.out / "kubeconfig"),
                  "--context", self.ctx, "-n", NS]
        uid = command(self.k + ["get", "namespace", NS, "-o", "jsonpath={.metadata.uid}"])
        if not uid or uid != (self.out / "namespace-uid").read_text().strip():
            raise ValueError("실습 네임스페이스 UID 불일치")

    def zk(self, action, path):
        output = command(self.k + ["exec", "deployment/zk-zookeeper", "--",
                                   "zkCli.sh", "-server", "localhost:2181",
                                   action, "/fluss/" + path])
        for line in output.splitlines():
            if action == "get" and line.startswith("{"):
                return json.loads(line)
            if action == "ls" and re.fullmatch(r"\[[0-9, ]*\]", line):
                return json.loads(line)
        raise ValueError("ZooKeeper의 레코드를 찾지 못했습니다: " + path)

    def event(self, **data):
        data["utc"] = now()
        with (self.out / "requests.jsonl").open("a") as log:
            log.write(json.dumps(data) + "\n")
        return data

    def sql(self, label, query, deadline=60, event_id=None, phase="init"):
        path = self.out / (label + ".txt")
        with path.open("x") as log:
            self.event(label=label, phase=phase, action="start", event_id=event_id)
            started = time.monotonic()
            sql = (BASE.parent / "steady-state/sql/connect.sql").read_text() + "\n" + query
            args = self.k + ["exec", "-i", "flink-client", "--", "timeout",
                             "--kill-after=3s", str(deadline), "/opt/flink/bin/sql-client.sh",
                             "-f", "/dev/stdin"]
            try:
                result = subprocess.run(args, text=True, input=sql, stdout=log,
                                        stderr=subprocess.STDOUT, timeout=deadline + 12)
                code = result.returncode
            except subprocess.TimeoutExpired:
                code = None
        output = re.sub(r"\x1b\[[0-9;]*m", "", path.read_text())
        ok = code == 0 and "[ERROR]" not in output
        details = {}
        if event_id is not None:
            ok = ok and "Complete execution of the SQL update statement." in output
        elif ok and query.lstrip().startswith("SELECT"):
            ledger = (self.out / "requests.jsonl").read_text().splitlines()
            try:
                checked_rows(output, map(json.loads, ledger), label)
            except ValueError as error:
                details["row_error"] = str(error)
                print(error)
                ok = False
        self.event(label=label, phase=phase, action="end", event_id=event_id,
                   returncode=code, confirmed=bool(ok), elapsed_s=round(time.monotonic()-started, 2),
                   **details)
        return bool(ok)

    def write(self, event_id, phase, seconds=60):
        return self.sql("write-" + str(event_id),
                        f"INSERT INTO ops.outage_events VALUES ({event_id}, '{phase}');\n",
                        seconds, event_id, phase)

    def read(self, label, phase, seconds=60):
        return self.sql(label, "SELECT event_id, note FROM ops.outage_events ORDER BY event_id;\n",
                        seconds, phase=phase)

    def validate_kind(self):
        lab = (self.out / "kind-name").read_text().strip()
        if not re.fullmatch(r"fluss-outage-[a-z0-9-]+", lab) or self.ctx != "kind-" + lab:
            raise ValueError("이 실행 디렉터리의 전용 kind 이름·컨텍스트를 확인하세요")
        kubeconfig = command(["kind", "get", "kubeconfig", "--name", lab])
        check = ["get", "ns", "kube-system", "-o", "jsonpath={.metadata.uid}"]
        direct = command(["kubectl", "--kubeconfig=/dev/stdin"] + check, input=kubeconfig)
        if (self.out / "kind-cluster-uid").exists():
            engine = command(["docker", "info", "--format", "{{.ID}}"]).strip()
            if (engine != (self.out / "docker-engine-id").read_text().strip()
                    or direct != (self.out / "kind-cluster-uid").read_text().strip()):
                raise ValueError("시작할 때 기록한 Docker 엔진·클러스터와 다릅니다")
        if not direct or direct != command(self.k + check):
            raise ValueError("Docker의 kind와 kubectl 컨텍스트가 서로 다릅니다")
        return lab

    def container(self, target):
        lab = self.validate_kind()
        obj, = json.loads(command(["docker", "inspect", "--type", "container", target]))
        labels = obj["Config"]["Labels"]
        if (labels.get("io.x-k8s.kind.cluster") != lab or
                labels.get("io.x-k8s.kind.role") != "worker" or
                not re.fullmatch(re.escape(lab) + r"-worker[0-9]*", obj["Name"][1:])):
            raise ValueError("전용 kind 워커의 이름과 Docker 레이블을 확인하세요")
        return obj

"""Replay cleanup and journal failures without deleting a cluster. Run from the book root."""
from contextlib import redirect_stderr
import errno
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import Mock, patch

examples = Path("examples").resolve()
sys.path.insert(0, str(examples / "worker-outage"))
import exercise

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    commands = root / "bin"
    commands.mkdir()
    environment = dict(os.environ, PATH=str(commands) + os.pathsep + os.environ["PATH"],
                       LAB_AUDIT=str(root / "calls"))
    uid = "12345678-1234-1234-1234-123456789012"
    programs = {
        "kind": '''if [[ $1 == get ]]; then echo config; else echo DELETE_KIND >> "$LAB_AUDIT"; fi''',
        "docker": '''echo "$ENGINE"''',
        "kubectl": '''
if [[ $1 == --kubeconfig=/dev/stdin ]]; then cat >/dev/null; fi
case " $* " in
  *" current-context "*) echo "$CONTEXT" ;;
  *" kube-system "*) [[ $SCENARIO != api-error ]] || exit 17; echo "$CLUSTER_UID" ;;
  *" get namespace "*) echo "$NAMESPACE_UID" ;;
  *" delete --raw "*) cat >/dev/null; echo DELETE_NS >> "$LAB_AUDIT" ;;
  *" wait "*) : ;;
  *) exit 19 ;;
esac'''}
    for name, code in programs.items():
        path = commands / name
        path.write_text("#!/usr/bin/env bash\nset -eu\n" + code + "\n")
        path.chmod(0o755)
    for chapter in ["outage", "diag", "volume"]:
        out = root / chapter
        out.mkdir()
        context = "kind-fluss-" + chapter + "-test"
        for name, value in {"kubeconfig": "fixture", "kube-context": context,
                            "namespace-uid": uid, "kind-cluster-uid": uid,
                            "docker-engine-id": "original"}.items():
            (out / name).write_text(value + "\n")
        for scenario in ["namespace-uid", "cluster-uid", "wrong-engine", "api-error", "valid"]:
            (root / "calls").write_text("")
            result = subprocess.run(
                ["bash", examples / "kind/dedicated.sh", "delete", out, chapter],
                env=dict(environment, SCENARIO=scenario, CONTEXT=context,
                         ENGINE="different" if scenario == "wrong-engine" else "original",
                         CLUSTER_UID="different" if scenario == "cluster-uid" else uid,
                         NAMESPACE_UID="different" if scenario == "namespace-uid" else uid),
                capture_output=True, text=True, timeout=15)
            calls = (root / "calls").read_text().splitlines()
            if scenario == "valid":
                assert result.returncode == 0 and calls == ["DELETE_NS", "DELETE_KIND"], result.stderr
            else:
                assert result.returncode and not calls, (chapter, scenario, result.stderr, calls)
            print(chapter, scenario, "exit", result.returncode, "cluster deletes", calls.count("DELETE_KIND"))

    saved = Path("test-results/volume-recovery/2026-12-09-cold-kind")
    for condition in ["original", "wrong-table", "wrong-bucket", "extra-row", "no-footer"]:
        copy = root / condition
        shutil.copytree(saved, copy)
        if condition in ["wrong-table", "wrong-bucket"]:
            for name in ["files-before.txt", "files-after.txt", "segments-down.txt", "segments-after.txt"]:
                p = copy / name
                alt = "other-9/log-0" if condition == "wrong-table" else "volume_events-0/log-7"
                p.write_text(p.read_text().replace("volume_events-0/log-0", alt))
        if condition in ["extra-row", "no-footer"]:
            p = copy / "read-1203.txt"
            lines = p.read_text().splitlines()
            i = next(i for i, line in enumerate(lines) if line.startswith("3 rows in set"))
            if condition == "extra-row":
                lines[i] = lines[i].replace("3 rows", "4 rows")
                lines.insert(i-1, "| 1203 | bad note |")
            else:
                lines = lines[:i]
            p.write_text("\n".join(lines)+"\n")
        result = subprocess.run([sys.executable, examples / "volume-recovery/check.py", copy],
                                capture_output=True, text=True)
        assert (condition == "original") == (result.returncode == 0), (condition, result.stderr)
        print("volume", condition, "exit", result.returncode)

with tempfile.TemporaryDirectory() as tmp:
    lab = Mock()
    lab.out = Path(tmp)
    lab.k = ["kubectl"]
    cid = "recorded-container-id"
    worker = "fluss-outage-test-worker"
    target = {"target_container": cid, "target_worker": worker, "leader": 0,
              "replicas": [0, 1, 2], "pods": {}}
    (lab.out / "target.json").write_text(json.dumps(target))
    lab.container.return_value = {"Name": "/" + worker, "Id": cid, "State": {"Running": True}}
    events = []
    original_error = OSError(errno.ENOSPC, "stop-returned: no disk space")
    def event(action):
        events.append(action)
        if action == "stop-returned":
            raise original_error
        if action.startswith("start-"):
            raise OSError(errno.ENOSPC, "no disk space")
    lab.event.side_effect = event
    calls = []
    def command(cmd, **options):
        if cmd[0] == "kubectl":
            return json.dumps({"items": []})
        calls.append(cmd)
        return cid
    with patch.object(exercise, "command", command), patch.object(exercise, "Lab", return_value=lab), \
         patch.object(exercise, "sample", return_value={"ready": "True", "leader": 0, "isr": [0, 1, 2]}), \
         patch.object(sys, "argv", ["exercise.py", tmp]), redirect_stderr(io.StringIO()):
        try:
            exercise.main()
        except OSError as error:
            assert error is original_error
        else:
            raise AssertionError("missing journal failure")
    assert calls == [["docker", "stop", "--time", "0", cid], ["docker", "start", cid]], calls
    assert events == ["stop-request", "stop-returned", "start-request", "start-returned"], events
print("outage ENOSPC after stop: docker start calls 1, original stop-returned error preserved")

"""Read replica state until the stopped server departs or its replacement rejoins."""
import argparse
import json
import sys
import time
from subprocess import SubprocessError
from lab import Lab, POD, replacement_bound

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("directory")
p.add_argument("stage", choices=["down", "after"])
a = p.parse_args()
lab = Lab(a.directory)
before = json.loads((lab.out / "before.json").read_text())
target, = [int(i) for i, pod in before["servers"].items() if pod == POD]
assigned = set(before["assigned"])
until = time.monotonic() + 180
while time.monotonic() < until:
    try:
        state = lab.snapshot()
        expected = assigned - {target} if a.stage == "down" else assigned
        pod_ok = POD not in state["pods"] if a.stage == "down" else replacement_bound(before, state)
        registered = str(target) in state["servers"]
        if (pod_ok and registered == (a.stage == "after") and
                set(state["assigned"]) == assigned and set(state["isr"]) == expected
                and state["leader"] in expected):
            print(json.dumps(state, indent=2))
            break
    except (SubprocessError, ValueError, KeyError) as error:
        print(error, file=sys.stderr)
    time.sleep(2)
else:
    sys.exit("180초 동안 조건에 도달하지 못했습니다. 현재 상태와 서버 로그를 확인하세요")

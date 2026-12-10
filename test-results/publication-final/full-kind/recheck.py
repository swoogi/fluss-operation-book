"""보관한 kind 출력으로 결과 판정과 두 실패 대조를 다시 실행한다."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


here = Path(__file__).resolve().parent
examples = here.parents[2] / "examples"


def run(tool, *args, expect_success=True):
    result = subprocess.run(
        [sys.executable, str(examples / tool), *map(str, args)],
        capture_output=True, text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    if (result.returncode == 0) != expect_success:
        raise SystemExit(f"{tool}: 예상과 다른 종료 코드 {result.returncode}\n"
                         + result.stdout + result.stderr)
    return result.stdout if expect_success else result.stderr


run("tablet-pvc/check-replacement.py", here / "ch2")
run("config-change/verify.py", here / "ch7")
scale = here / "ch8"
run("scale-rebalance/check.py", scale)
run("scale-rebalance/probe_verify.py", scale)
assert json.loads(run("scale-rebalance/window.py", scale, "report")) == json.loads(
    (scale / "summary.json").read_text())
rolling = here / "ch9"
for target in (2, 1, 0):
    run("rolling-maintenance/check.py", rolling / f"after-{target}.json", target,
        "--previous", rolling / f"pre-{target}.json")
for event_id in range(900, 904):
    run("rolling-maintenance/verify-read.py", rolling / f"read-{event_id}.txt", event_id)
run("worker-outage/check.py", here / "ch10")
run("volume-recovery/check.py", here / "ch12")
print("보관한 PVC, 설정, 증설, 순차 교체, 워커 장애, 새 볼륨 복구 기록 판정 통과")

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    pvc = work / "ch2"
    shutil.copytree(here / "ch2", pvc)
    after = pvc / "after.txt"
    lines = ["pv_uid=wrong-volume" if line.startswith("pv_uid=") else line
             for line in after.read_text().splitlines()]
    after.write_text("\n".join(lines) + "\n")
    print("다른 PV:", run("tablet-pvc/check-replacement.py", pvc, expect_success=False).strip())

    vol = work / "ch12"
    shutil.copytree(here / "ch12", vol)
    query = vol / "read-1203.txt"
    data, footer, _ = query.read_text().partition("3 rows in set")
    assert footer, "원자료에서 최종 조회의 완료 행수를 찾을 수 없습니다."
    query.write_text(data)
    print("중간에 잘린 SQL:", run("volume-recovery/check.py", vol, expect_success=False).strip())

"""Replay the SQL verdicts from the kind run in a temporary directory."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
examples = here.parents[2] / "examples"


def check(script, args, expected):
    run = subprocess.run([sys.executable, str(script), *map(str, args)],
                         text=True, capture_output=True)
    print(f"{Path(args[0]).name}: exit={run.returncode}",
          (run.stdout if run.returncode == 0 else run.stderr).strip())
    if run.returncode != expected:
        raise SystemExit("Unexpected exit code")


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    checker = examples / "rustfs/verify-read.py"
    for phase, code in [("healthy", 0), ("recovered", 0), ("hash-null", 1)]:
        attempt = root / phase
        attempt.mkdir()
        sql = attempt / (phase + ".txt")
        shutil.copyfile(here / sql.name, sql)
        baseline = [root / "healthy/rows.json"] if phase == "recovered" else []
        check(checker, [sql, *baseline], code)
    truncated = root / "no-footer.txt"
    lines = (here / "healthy.txt").read_text().splitlines()
    truncated.write_text("\n".join(lines[:-1]) + "\n")
    check(checker, [truncated], 1)

    check(examples / "rustfs/verify-offline.py", [here / "download-error.txt", here / "storage.txt"], 0)
    access = shutil.copytree(here / "access", root / "access")
    checker = examples / "client-access/verify-results.py"
    check(checker, [access], 0)
    schema = access / "after-describe.log"
    shutil.copyfile(here / "schema-three.txt", schema)
    check(checker, [access], 1)
    lines = (here / "access/after-describe.log").read_text().splitlines()
    schema.write_text("\n".join(lines[:-1]) + "\n")
    check(checker, [access], 1)

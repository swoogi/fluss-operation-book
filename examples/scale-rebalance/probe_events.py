"""Read the TSV written by ScaleProbe; diagnostics belong in probe-client.log."""
import csv
import math

COLUMNS = ("op", "status", "start_ms", "end_ms", "elapsed_ms", "id", "bucket", "offset", "detail")
STATUSES = {"write": {"ok", "error", "timeout"}, "poll": {"ok", "empty", "error"}, "row": {"ok"}}


def read_probe_events(path):
    with path.open(newline="", encoding="utf-8") as source:
        reader = csv.reader(source, delimiter="\t", quoting=csv.QUOTE_NONE)
        if tuple(next(reader, [])) != COLUMNS:
            raise SystemExit(f"{path.name}: 요청 장부의 열 이름을 확인하세요.")
        for fields in reader:
            where = f"{path.name}:{reader.line_num}"
            if len(fields) != len(COLUMNS):
                raise SystemExit(f"{where}: 요청 장부에 {len(COLUMNS)}열이 필요합니다. 원본과 클라이언트 로그를 보존하세요.")
            event = dict(zip(COLUMNS, fields))
            if event["status"] not in STATUSES.get(event["op"], ()):
                raise SystemExit(f"{where}: 요청 종류 또는 상태를 확인하세요.")
            try:
                for column in ("start_ms", "end_ms", "id", "bucket", "offset"):
                    int(event[column])
                elapsed = float(event["elapsed_ms"])
            except ValueError as error:
                raise SystemExit(f"{where}: 시각·지연·식별자에 숫자가 필요합니다.") from error
            if not math.isfinite(elapsed) or elapsed < 0:
                raise SystemExit(f"{where}: 요청 지연을 확인하세요.")
            yield event

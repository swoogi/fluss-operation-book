"""Read the complete Flink SQL Client table for SELECT event_id, note."""
from pathlib import Path
import re


def read_event_rows(path: Path) -> list:
    text = re.sub(r"\x1b\[[0-9;]*m", "", path.read_text())
    if "[ERROR]" in text:
        raise SystemExit(f"{path.name}: SQL 오류가 있습니다.")
    lines = text.splitlines()
    headers = [i for i, line in enumerate(lines)
               if re.fullmatch(r"\|\s*event_id\s*\|\s*note\s*\|", line)]
    if len(headers) != 1:
        raise SystemExit(f"{path.name}: event_id, note 결과 표 하나가 필요합니다.")
    index = headers[0] + 1
    if index >= len(lines) or not re.fullmatch(r"\+-+\+-+\+", lines[index]):
        raise SystemExit(f"{path.name}: 결과 표의 열 구분선을 확인하세요.")
    border = lines[index]
    rows = []
    index += 1
    while index < len(lines) and lines[index] != border:
        row = re.fullmatch(r"\|\s*(\d+)\s*\|([^|]*)\|", lines[index])
        if row is None:
            raise SystemExit(f"{path.name}:{index + 1}: 두 열의 데이터 행이 필요합니다.")
        rows.append((row[1], row[2].strip()))
        index += 1
    footer = lines[index + 1] if index + 1 < len(lines) else ""
    count = re.fullmatch(r"(\d+) rows? in set(?: \([^()]+\))?", footer)
    if not count or int(count[1]) != len(rows):
        raise SystemExit(f"{path.name}: 표 종료와 SQL 완료 건수를 확인하세요.")
    return rows

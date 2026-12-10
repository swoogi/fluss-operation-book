"""Read and validate a complete Flink SQL Client result table."""
from pathlib import Path
import re


def read_sql_table(path: Path, columns: tuple) -> list:
    return parse_sql_table(path.read_text(), columns, path.name)


def parse_sql_table(text: str, columns: tuple, source: str = "SQL") -> list:
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    if "[ERROR]" in text:
        raise SystemExit(f"{source}: SQL 오류가 있습니다.")
    lines = text.splitlines()
    header = re.compile(r"\|\s*" + r"\s*\|\s*".join(map(re.escape, columns)) + r"\s*\|")
    headers = [i for i, line in enumerate(lines) if header.fullmatch(line)]
    if len(headers) != 1:
        raise SystemExit(f"{source}: {', '.join(columns)} 결과 표 하나가 필요합니다.")
    start = headers[0]
    index = start + 1
    if index >= len(lines) or not re.fullmatch(r"\+" + r"-+\+" * len(columns), lines[index]):
        raise SystemExit(f"{source}: 결과 표의 열 구분선을 확인하세요.")
    border = lines[index]
    rows = []
    index += 1
    while index < len(lines) and lines[index] != border:
        cells = lines[index].split("|")
        if len(cells) != len(columns) + 2 or cells[0] or cells[-1]:
            raise SystemExit(f"{source}:{index + 1}: 결과 행의 열 수와 경계를 확인하세요.")
        rows.append(tuple(cell.strip() for cell in cells[1:-1]))
        index += 1
    footer = lines[index + 1] if index + 1 < len(lines) else ""
    count = re.fullmatch(r"(\d+) rows? in set(?: \([^()]+\))?", footer)
    if not count or int(count[1]) != len(rows):
        raise SystemExit(f"{source}: 표 종료와 SQL 완료 건수를 확인하세요.")
    if any(line.startswith("|") or re.match(r"^\d+ rows? in set\b", line)
           for line in lines[:start] + lines[index + 2:]):
        raise SystemExit(f"{source}: 선택한 결과 표 밖에 추가 SQL 결과가 있습니다.")
    return rows


def read_event_rows(path: Path) -> list:
    rows = read_sql_table(path, ("event_id", "note"))
    if any(not re.fullmatch(r"\d+", event_id) for event_id, _ in rows):
        raise SystemExit(f"{path.name}: event_id에는 숫자가 필요합니다.")
    return rows

import csv
import io
from typing import Generator


def parse_csv(content: bytes) -> tuple[list[dict], int]:
    text = content.decode("utf-8-sig")  # handle BOM
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    return rows, len(rows)


def iter_csv(content: bytes) -> Generator[tuple[int, dict], None, None]:
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    for i, row in enumerate(reader, start=1):
        yield i, dict(row)

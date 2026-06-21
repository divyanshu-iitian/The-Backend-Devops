import csv
import io


def parse_csv(content: bytes) -> list[dict]:
    text = content.decode("utf-8-sig")  # handle BOM if present
    reader = csv.DictReader(io.StringIO(text))
    return [dict(row) for row in reader]

from io import BytesIO

from openpyxl import Workbook, load_workbook

from security import fail


def make_template(headers: list) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def clean(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def read_rows(content: bytes, headers: list) -> list:
    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception:
        fail(400, "INVALID_FILE", "File không phải Excel (.xlsx) hợp lệ")
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        fail(400, "INVALID_FILE", "File trống")
    head = []
    for v in rows[0]:
        head.append(clean(v).lower())
    head = head[: len(headers)]
    expected = []
    for h in headers:
        expected.append(h.lower())
    if head != expected:
        fail(400, "WRONG_COLUMNS", "File không đúng cột của file mẫu: " + ", ".join(headers))
    result = []
    for index, row in enumerate(rows[1:], start=2):
        values = []
        for v in row:
            values.append(clean(v))
        values = values[: len(headers)]
        values += [""] * (len(headers) - len(values))
        if not any(values):
            continue
        result.append((index, dict(zip(headers, values))))
    return result

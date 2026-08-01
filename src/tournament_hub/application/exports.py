import csv
import io
import json
from collections.abc import Iterable
from typing import Any

from openpyxl import Workbook


EXPORT_HEADERS = [
    "match_number",
    "stage",
    "round",
    "participant_a_id",
    "participant_b_id",
    "score_a",
    "score_b",
    "winner_id",
    "status",
]


def export_csv(rows: Iterable[dict[str, Any]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=EXPORT_HEADERS, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def export_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2, default=str).encode("utf-8")


def export_xlsx(rows: Iterable[dict[str, Any]], *, title: str) -> bytes:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Матчи"
    worksheet.append(EXPORT_HEADERS)
    for row in rows:
        worksheet.append([row.get(header) for header in EXPORT_HEADERS])
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    worksheet.sheet_properties.pageSetUpPr.fitToPage = True

    meta = workbook.create_sheet("Турнир")
    meta.append(["Название", title])
    meta.append(["Экспорт", "Tournament Hub v0.2"])

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()

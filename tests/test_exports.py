import json

from openpyxl import load_workbook

from tournament_hub.application.exports import export_csv, export_json, export_xlsx


ROWS = [
    {
        "match_number": 1,
        "stage": "winners",
        "round": 1,
        "participant_a_id": "a",
        "participant_b_id": "b",
        "score_a": 2,
        "score_b": 1,
        "winner_id": "a",
        "status": "completed",
    }
]


def test_csv_export_contains_utf8_bom_and_headers() -> None:
    content = export_csv(ROWS)
    assert content.startswith(b"\xef\xbb\xbf")
    assert b"match_number" in content
    assert b"winners" in content


def test_json_export_keeps_unicode() -> None:
    content = export_json({"name": "Летний кубок"})
    assert json.loads(content)["name"] == "Летний кубок"


def test_xlsx_export_creates_workbook() -> None:
    content = export_xlsx(ROWS, title="Demo Cup")
    workbook = load_workbook(filename=__import__("io").BytesIO(content), read_only=True)
    assert workbook.sheetnames == ["Матчи", "Турнир"]
    assert workbook["Матчи"]["A2"].value == 1

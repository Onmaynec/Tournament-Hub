from datetime import UTC, datetime
from uuid import UUID

from tournament_hub.application.report_exports import (
    ProductionReportDocument,
    render_production_report_csv,
    render_production_report_pdf,
)


def document() -> ProductionReportDocument:
    return ProductionReportDocument(
        report_id=UUID(int=10),
        match_id=UUID(int=11),
        version=2,
        grade="A",
        summary="Production grade A: 2 clips ready.",
        generated_at=datetime(2026, 8, 2, 10, 30, tzinfo=UTC),
        metrics={"ready_clips": 2, "failed_clips": 0, "healthy": True},
    )


def test_csv_report_contains_metadata_and_metrics() -> None:
    payload = render_production_report_csv(document()).decode("utf-8-sig")
    assert "field,value" in payload
    assert "grade,A" in payload
    assert "ready_clips,2" in payload
    assert "healthy,true" in payload


def test_pdf_report_has_valid_envelope_and_content() -> None:
    payload = render_production_report_pdf(document())
    assert payload.startswith(b"%PDF-1.4")
    assert payload.endswith(b"%%EOF\n")
    assert b"Tournament Hub Production Report" in payload
    assert b"Grade: A" in payload
    assert b"ready_clips: 2" in payload

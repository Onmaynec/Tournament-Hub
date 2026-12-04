from __future__ import annotations

import csv
import io
import textwrap
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ProductionReportDocument:
    report_id: UUID
    match_id: UUID
    version: int
    grade: str
    summary: str
    generated_at: datetime
    metrics: dict[str, object]


def render_production_report_csv(document: ProductionReportDocument) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("field", "value"))
    writer.writerow(("report_id", document.report_id))
    writer.writerow(("match_id", document.match_id))
    writer.writerow(("version", document.version))
    writer.writerow(("grade", document.grade))
    writer.writerow(("summary", document.summary))
    writer.writerow(("generated_at", document.generated_at.isoformat()))
    for key, value in sorted(document.metrics.items()):
        writer.writerow((key, _scalar_text(value)))
    return output.getvalue().encode("utf-8-sig")


def render_production_report_pdf(document: ProductionReportDocument) -> bytes:
    lines = [
        "Tournament Hub Production Report",
        f"Report ID: {document.report_id}",
        f"Match ID: {document.match_id}",
        f"Version: {document.version}",
        f"Grade: {document.grade}",
        f"Generated: {document.generated_at.isoformat()}",
        "",
    ]
    lines.extend(textwrap.wrap(f"Summary: {document.summary}", width=88) or ["Summary:"])
    lines.append("")
    lines.append("Metrics")
    for key, value in sorted(document.metrics.items()):
        lines.extend(textwrap.wrap(f"{key}: {_scalar_text(value)}", width=88))
    return _build_simple_pdf(lines)


def _scalar_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str | int | float | UUID):
        return str(value)
    return str(value)


def _pdf_escape(value: str) -> str:
    ascii_value = value.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_simple_pdf(lines: list[str]) -> bytes:
    commands = ["BT", "/F1 15 Tf", "50 790 Td"]
    for index, line in enumerate(lines):
        if index == 1:
            commands.append("/F1 10 Tf")
        if index:
            commands.append("0 -16 Td")
        commands.append(f"({_pdf_escape(line)}) Tj")
    commands.append("ET")
    stream = "\n".join(commands).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, object_body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode())
        output.extend(object_body)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode()
    )
    return bytes(output)

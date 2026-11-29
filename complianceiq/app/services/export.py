"""Export a gap analysis report as PDF or DOCX - a compliance officer's
actual deliverable is a document to forward, not a chat window."""
import io
from datetime import datetime


def to_pdf_bytes(title: str, report_text: str, sources: list[str]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=2 * cm, bottomMargin=2 * cm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleX", parent=styles["Title"], fontSize=18)
    body_style = ParagraphStyle("BodyX", parent=styles["Normal"], fontSize=10, leading=14)

    story = [
        Paragraph(title, title_style),
        Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", styles["Normal"]),
        Spacer(1, 12),
    ]
    for line in report_text.split("\n"):
        safe = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if safe.strip():
            story.append(Paragraph(safe, body_style))
        else:
            story.append(Spacer(1, 6))

    if sources:
        story.append(Spacer(1, 12))
        story.append(Paragraph("Documents Analyzed:", styles["Heading3"]))
        for s in sources:
            story.append(Paragraph(f"- {s}", body_style))

    doc.build(story)
    return buf.getvalue()


def to_docx_bytes(title: str, report_text: str, sources: list[str]) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading(title, level=1)
    doc.add_paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")

    for line in report_text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("## "):
            doc.add_heading(stripped[3:], level=2)
        elif stripped.startswith("**") and stripped.endswith("**"):
            p = doc.add_paragraph()
            p.add_run(stripped.strip("*")).bold = True
        elif stripped.startswith("- "):
            doc.add_paragraph(stripped[2:], style="List Bullet")
        elif stripped:
            doc.add_paragraph(stripped)

    if sources:
        doc.add_heading("Documents Analyzed", level=2)
        for s in sources:
            doc.add_paragraph(s, style="List Bullet")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()

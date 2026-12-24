"""Write redacted text to a new PDF, so no hidden layer of the original survives."""

import io
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def text_to_pdf(text: str) -> bytes:
    """Render plain text. The original filename is left out: it can contain personal data."""
    buffer = io.BytesIO()
    margins = dict.fromkeys(("leftMargin", "rightMargin", "topMargin", "bottomMargin"), 20 * mm)
    document = SimpleDocTemplate(buffer, pagesize=A4, title="Redacted document", **margins)
    styles = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=styles["Normal"], fontSize=10, leading=14)
    marked = ParagraphStyle("marked", parent=body, textColor=(0.7, 0, 0))

    story = [Paragraph("Redacted document", styles["Heading2"]), Spacer(1, 4 * mm)]
    for line in text.splitlines():
        if line.strip():
            style = marked if "[REDACTED]" in line or "****" in line else body
            story.append(Paragraph(escape(line), style))
        else:
            story.append(Spacer(1, 3 * mm))
    document.build(story)
    return buffer.getvalue()

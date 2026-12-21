"""Pod graduation certificate (A4 landscape PDF) in the Wild Hound brand colours."""

import io
from datetime import datetime

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from apps.core.brand import logo_bytes

FOREST = HexColor("#1D3525")
CREAM = HexColor("#EFE8D3")
CANVAS = HexColor("#FBF8EE")
TAN = HexColor("#CDBB8A")
SAGE = HexColor("#5A675C")
BRASS = HexColor("#8C6A38")


def _fit(c: canvas.Canvas, text: str, font: str, size: float, max_w: float) -> float:
    while size > 10 and c.stringWidth(text, font, size) > max_w:
        size -= 1
    return size


def _mountains(c: canvas.Canvas, cx: float, cy: float, s: float) -> None:
    c.setStrokeColor(CREAM)
    c.setLineWidth(1.6)
    c.setLineJoin(1)
    p = c.beginPath()
    p.moveTo(cx - 13 * s, cy - 7 * s)
    p.lineTo(cx - 4 * s, cy + 7 * s)
    p.lineTo(cx + 1 * s, cy)
    p.lineTo(cx + 5 * s, cy + 5 * s)
    p.lineTo(cx + 13 * s, cy - 7 * s)
    p.close()
    c.drawPath(p, stroke=1, fill=0)
    c.circle(cx + 7.5 * s, cy + 10.5 * s, 2 * s, stroke=1, fill=0)


def render_certificate(*, dog_name: str, owner_name: str, pod_name: str, category: str,
                       weeks: int, completed_at: datetime, certificate_id: str,
                       line: str | None = None, badge: str = "WILD HOUND GRADUATE") -> bytes:
    buf = io.BytesIO()
    w, h = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(w, h))
    c.setTitle(f"Wild Hound Club certificate – {dog_name}")
    c.setAuthor("Wild Hound Club")

    # background + double border
    c.setFillColor(CANVAS)
    c.rect(0, 0, w, h, stroke=0, fill=1)
    c.setStrokeColor(FOREST)
    c.setLineWidth(6)
    c.roundRect(24, 24, w - 48, h - 48, 18, stroke=1, fill=0)
    c.setStrokeColor(TAN)
    c.setLineWidth(1)
    c.roundRect(38, 38, w - 76, h - 76, 12, stroke=1, fill=0)

    # brand logo (falls back to the drawn seal if the logo can't be fetched)
    logo = logo_bytes(512)
    if logo:
        c.drawImage(ImageReader(io.BytesIO(logo)), w / 2 - 36, h - 142, 72, 72, mask="auto")
    else:
        c.setFillColor(FOREST)
        c.circle(w / 2, h - 105, 30, stroke=0, fill=1)
        _mountains(c, w / 2, h - 107, 1.5)

    c.setFillColor(BRASS)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(w / 2, h - 158, "W I L D   H O U N D   C L U B")

    c.setFillColor(FOREST)
    c.setFont("Times-Bold", 34)
    c.drawCentredString(w / 2, h - 202, "Certificate of Completion")

    c.setFillColor(SAGE)
    c.setFont("Times-Italic", 15)
    c.drawCentredString(w / 2, h - 236, "This certifies that")

    c.setFillColor(FOREST)
    size = _fit(c, dog_name, "Times-Bold", 54, w - 200)
    c.setFont("Times-Bold", size)
    c.drawCentredString(w / 2, h - 296, dog_name)
    c.setStrokeColor(TAN)
    c.setLineWidth(1)
    c.line(w / 2 - 170, h - 310, w / 2 + 170, h - 310)

    c.setFillColor(SAGE)
    c.setFont("Times-Roman", 14)
    c.drawCentredString(w / 2, h - 334, line or f"trained by {owner_name}, has completed the {weeks}-week Training Pod challenge")

    c.setFillColor(FOREST)
    size = _fit(c, pod_name, "Times-Bold", 24, w - 200)
    c.setFont("Times-Bold", size)
    c.drawCentredString(w / 2, h - 370, f"“{pod_name}”")
    c.setFillColor(BRASS)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(w / 2, h - 392, category.upper())

    # badge line
    c.setFillColor(FOREST)
    c.roundRect(w / 2 - 105, h - 440, 210, 28, 14, stroke=0, fill=1)
    c.setFillColor(CREAM)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(w / 2, h - 430, badge)

    # footer
    c.setFillColor(SAGE)
    c.setFont("Helvetica", 10)
    c.drawString(80, 70, f"Awarded {completed_at.strftime('%d/%m/%Y')}")
    c.drawRightString(w - 80, 70, f"Certificate ID {certificate_id[:8].upper()}")
    c.setFont("Times-Italic", 12)
    c.drawCentredString(w / 2, 70, "Train together. Explore together. Grow together.")

    c.showPage()
    c.save()
    return buf.getvalue()

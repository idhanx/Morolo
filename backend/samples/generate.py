"""Create the synthetic sample files. All people and numbers are invented."""

import io

from docx import Document
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from backend.samples import sample_path
from backend.services.indian_id_recognizer import aadhaar_checksum_ok


def fake_aadhaar(prefix: str) -> str:
    """Append the check digit, so samples exercise the checksum rule."""
    number = next(prefix + str(d) for d in range(10) if aadhaar_checksum_ok(prefix + str(d)))
    return f"{number[:4]} {number[4:8]} {number[8:]}"


FORM = [
    "EMPLOYEE VERIFICATION FORM (SYNTHETIC SAMPLE)",
    "",
    "Name: Rajesh Kumar",
    "Department: Engineering",
    f"Aadhaar Number: {fake_aadhaar('99990000111')}",
    "PAN: ZZZPK1234Z",
    "Driving Licence: MH0220190000123",
    "Email: rajesh.kumar@example.com",
    "Phone: +91 98765 00000",
    "",
    "Order reference 100000000001 is not personal data.",
]
SCAN = [
    "ADDRESS PROOF (SYNTHETIC SAMPLE)",
    "",
    "Name: Priya Sharma",
    f"Aadhaar: {fake_aadhaar('99990000222')}",
    "Mobile: 98765 00001",
]
REPORT = [
    "QUARTERLY PERFORMANCE REPORT",
    "",
    "The engineering team delivered 12 features this quarter.",
    "Uptime was 99.97% across all services.",
    "Deployments: 47. Incidents: 3, all resolved within target.",
]


def picture(lines: list[str]) -> Image.Image:
    """Draw lines the way a clean 200 DPI scan would look."""
    image = Image.new("RGB", (1650, 120 + 75 * len(lines)), "white")
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((90, 60 + 75 * i), line, fill="black", font=ImageFont.load_default(size=42))
    return image


def write_pdf(name: str, lines: list[str], scan: Image.Image | None = None) -> None:
    """One typed page, then optionally one image-only page."""
    page = canvas.Canvas(str(sample_path(name)), invariant=1)
    page.setFont("Helvetica", 12)
    for i, line in enumerate(lines):
        page.drawString(60, 770 - 24 * i, line)
    page.showPage()
    if scan:
        buffer = io.BytesIO()
        scan.save(buffer, "PNG")
        width = 480
        height = width * scan.height / scan.width
        page.drawImage(ImageReader(buffer), 57, 780 - height, width, height)
        page.showPage()
    page.save()


def write_docx() -> None:
    """Personal data in places that paragraph-only readers miss."""
    document = Document()
    document.sections[0].header.paragraphs[0].text = "Vendor PAN: ZZZPS5678Z"
    document.add_heading("Vendor onboarding (synthetic sample)", 1)
    document.add_paragraph("Contact details are listed in the table below.")
    rows = [
        ("Contact name", "Priya Sharma"),
        ("Aadhaar", fake_aadhaar("99990000333")),
        ("Email", "priya.sharma@example.com"),
        ("Phone", "+91-9876500002"),
    ]
    table = document.add_table(len(rows), 2)
    for row, values in zip(table.rows, rows, strict=True):
        for cell, value in zip(row.cells, values, strict=True):
            cell.text = value
    document.save(sample_path("vendor-table.docx"))


if __name__ == "__main__":
    write_pdf("employee-form.pdf", FORM)
    write_pdf("mixed-scan.pdf", REPORT, picture(SCAN))
    write_pdf("quarterly-report.pdf", REPORT)
    picture(SCAN).save(sample_path("scanned-id.png"))
    write_docx()

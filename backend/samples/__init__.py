"""Built-in synthetic documents. Rebuild them with ``python -m backend.samples.generate``."""

from pathlib import Path

SAMPLES = {
    "employee-form.pdf": "Typed form with Aadhaar, PAN, driving licence, email and phone",
    "vendor-table.docx": "Word file with personal data inside a table and the page header",
    "scanned-id.png": "Picture of a form, read with OCR",
    "mixed-scan.pdf": "Typed page followed by a scanned page",
    "quarterly-report.pdf": "Business report with no personal data",
}


def sample_path(name: str) -> Path:
    """Path of a known sample."""
    return Path(__file__).parent / name

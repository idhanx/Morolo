"""Text extraction from PDF, DOCX and images, with OCR where needed."""

import io
import logging
import re
from dataclasses import dataclass

import pytesseract
from docx import Document as DocxDocument
from lxml import etree
from pdf2image import convert_from_bytes
from pdfminer.high_level import extract_pages
from pdfminer.layout import LTFigure, LTImage, LTTextContainer
from PIL import Image, ImageEnhance, ImageFilter

from backend.core.config import settings
from backend.core.types import ScanType

logger = logging.getLogger(__name__)

# An image covering more than this share of a typed page is also read with OCR.
IMAGE_AREA_THRESHOLD = 0.05
_DOCX_TEXT_PARTS = re.compile(r"/word/(document|header\d*|footer\d*|footnotes|endnotes|comments)\.xml")
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class UnreadableDocumentError(Exception):
    """The file cannot be processed; retrying will not help. The message is shown to users."""


@dataclass
class ExtractedText:
    """Result of text extraction from a document."""

    text: str
    scan_type: ScanType
    page_count: int
    char_count: int


def _preprocess_image(image: Image.Image) -> Image.Image:
    """Grayscale, raise contrast, sharpen and enlarge small images for Tesseract."""
    image = ImageEnhance.Contrast(image.convert("L")).enhance(2.0).filter(ImageFilter.SHARPEN)
    width, height = image.size
    if width < 1000:
        scale = min(1000 / width, 4)
        image = image.resize((int(width * scale), int(height * scale)), Image.LANCZOS)
    return image


def _ocr_image(image: Image.Image) -> str:
    """OCR with the configured languages that are installed. Blank images return ''."""
    installed = set(pytesseract.get_languages())
    languages = [lang for lang in settings.OCR_LANGUAGES.split("+") if lang in installed]
    return pytesseract.image_to_string(
        _preprocess_image(image), lang="+".join(languages) or "eng", config="--oem 3 --psm 3"
    )


def _images(item):
    """Yield images nested anywhere in a pdfminer layout item."""
    if isinstance(item, LTImage):
        yield item
    elif isinstance(item, LTFigure):
        for child in item:
            yield from _images(child)


class DocumentProcessor:
    """Service for extracting text from various document formats."""

    def __init__(self) -> None:
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD

    def _extract_pdf(self, data: bytes) -> tuple[str, ScanType, int]:
        """Read typed text and decide page by page whether OCR is needed as well."""
        texts: list[str] = []
        scanned = 0
        for number, page in enumerate(extract_pages(io.BytesIO(data)), start=1):
            if number > settings.MAX_PDF_PAGES:
                raise UnreadableDocumentError(
                    f"PDF has more than {settings.MAX_PDF_PAGES} pages"
                )
            typed = "".join(i.get_text() for i in page if isinstance(i, LTTextContainer))
            image_area = sum(i.width * i.height for item in page for i in _images(item))
            large_image = image_area > IMAGE_AREA_THRESHOLD * page.width * page.height
            if len(typed.strip()) < settings.OCR_CHAR_THRESHOLD or large_image:
                scanned += 1
                for image in convert_from_bytes(data, dpi=300, first_page=number, last_page=number):
                    typed += "\n" + _ocr_image(image)
            texts.append(typed)

        if not texts:
            raise UnreadableDocumentError("PDF has no pages")
        scan_type = (
            ScanType.TEXT if not scanned
            else ScanType.SCANNED if scanned == len(texts)
            else ScanType.MIXED
        )
        return "\n\n".join(texts), scan_type, len(texts)

    def _extract_docx(self, data: bytes) -> tuple[str, ScanType, int]:
        """Read body, tables, text boxes, headers, footers, notes, comments and images."""
        package = DocxDocument(io.BytesIO(data)).part.package
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        lines: list[str] = []
        has_images = False
        for part in package.iter_parts():
            if _DOCX_TEXT_PARTS.fullmatch(str(part.partname)):
                for paragraph in etree.fromstring(part.blob, parser).iter(f"{_W}p"):
                    lines.append(
                        "".join(
                            node.text or "" if node.tag == f"{_W}t" else "\t"
                            for node in paragraph.iter(f"{_W}t", f"{_W}tab")
                        )
                    )
            elif str(part.partname).startswith("/word/media/") and part.content_type in (
                "image/png", "image/jpeg",
            ):
                has_images = True
                lines.append(_ocr_image(Image.open(io.BytesIO(part.blob))))
        text = "\n".join(lines)
        return text, ScanType.MIXED if has_images else ScanType.TEXT, max(1, len(text) // 3000)

    def extract_text(self, file_bytes: bytes, filename: str) -> ExtractedText:
        """Extract text from a document based on its file extension."""
        extension = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
        try:
            if extension == "pdf":
                text, scan_type, pages = self._extract_pdf(file_bytes)
            elif extension == "docx":
                text, scan_type, pages = self._extract_docx(file_bytes)
            elif extension in ("png", "jpg", "jpeg"):
                text = _ocr_image(Image.open(io.BytesIO(file_bytes)))
                scan_type, pages = ScanType.SCANNED, 1
            else:
                raise UnreadableDocumentError(f"Unsupported file type: {extension!r}")
        except (UnreadableDocumentError, OSError, pytesseract.TesseractNotFoundError):
            raise
        except Exception as e:
            raise UnreadableDocumentError(
                "The file could not be read. It may be damaged or password protected."
            ) from e

        # PostgreSQL text cannot hold NUL characters.
        text = text.replace("\x00", "")
        if not text.strip():
            raise UnreadableDocumentError("No readable text was found in the file")
        logger.info("Extracted %d chars from %d page(s), %s", len(text), pages, scan_type.value)
        return ExtractedText(text, scan_type, pages, len(text))

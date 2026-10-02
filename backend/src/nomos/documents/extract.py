"""Bounded text extraction with per-page quality and OCR fallback."""

from dataclasses import dataclass
from io import BytesIO
import re
import subprocess
from zipfile import BadZipFile, ZipFile

from docx import Document
import pypdfium2 as pdfium


MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 50
MAX_TEXT = 2_000_000
MAX_OCR_PIXELS = 25_000_000


@dataclass(frozen=True)
class Page:
    number: int
    text: str
    method: str
    quality: float
    warning: str | None


@dataclass(frozen=True)
class Extraction:
    pages: list[Page]
    status: str
    method: str
    failure_code: str | None


def _quality(value: str) -> float:
    cleaned = value.strip()
    if not cleaned:
        return 0.0
    visible = sum(character.isalnum() for character in cleaned)
    return round(100 * visible / len(cleaned), 2)


def _page(number: int, value: str, method: str) -> Page:
    value = value.strip()[:MAX_TEXT]
    quality = _quality(value)
    warning = None if len(value) >= 30 and quality >= 35 else "low_text_quality"
    return Page(number, value, method, quality, warning)


def _ocr(page: pdfium.PdfPage) -> str:
    # The page size is attacker-controlled: bound the bitmap before pdfium allocates it.
    width, height = page.get_size()
    scale = min(2.0, (MAX_OCR_PIXELS / max(abs(width * height), 1)) ** 0.5)
    if scale < 0.5:
        raise ValueError("page_too_large")
    image = page.render(scale=scale).to_pil().convert("RGB")
    image_data = BytesIO()
    image.save(image_data, format="PNG")
    result = subprocess.run(["tesseract", "stdin", "stdout", "-l", "por+eng"],
                            input=image_data.getvalue(), capture_output=True, timeout=90, check=False)
    if result.returncode:
        raise ValueError("ocr_failed")
    return result.stdout.decode("utf-8", errors="replace")


def extract(data: bytes, media_type: str) -> Extraction:
    if not data or len(data) > MAX_BYTES:
        raise ValueError("file_size_invalid")
    if media_type == "text/plain":
        try:
            value = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            value = data.decode("cp1252", errors="replace")
        pages = [_page(1, value, "text_layer")]
    elif media_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        if not data.startswith(b"PK"):
            raise ValueError("invalid_docx")
        try:
            with ZipFile(BytesIO(data)) as archive:
                infos = archive.infolist()
                if len(infos) > 2000 or sum(item.file_size for item in infos) > 50 * 1024 * 1024:
                    raise ValueError("docx_too_large")
        except BadZipFile as error:
            raise ValueError("invalid_docx") from error
        doc = Document(BytesIO(data))
        value = "\n".join(p.text for p in doc.paragraphs)
        for table in doc.tables:
            value += "\n" + "\n".join(" | ".join(cell.text for cell in row.cells) for row in table.rows)
        pages = [_page(1, value, "text_layer")]
    elif media_type == "application/pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("invalid_pdf")
        pdf = pdfium.PdfDocument(data)
        if len(pdf) > MAX_PAGES:
            raise ValueError("too_many_pages")
        pages = []
        for index in range(len(pdf)):
            page = pdf[index]
            value = page.get_textpage().get_text_bounded().strip()
            method = "text_layer"
            if len(re.sub(r"\W", "", value)) < 30:
                method = "ocr"
                try:
                    value = _ocr(page)
                except (ValueError, subprocess.TimeoutExpired):
                    value = ""
            pages.append(_page(index + 1, value, method))
    else:
        raise ValueError("unsupported_media_type")
    total = sum(len(page.text) for page in pages)
    if total > MAX_TEXT:
        raise ValueError("too_much_text")
    usable = [page for page in pages if page.warning is None]
    if not usable:
        return Extraction(pages, "failed", "none", "no_useful_text")
    status = "ready" if len(usable) == len(pages) else "partial"
    methods = {page.method for page in pages}
    method = methods.pop() if len(methods) == 1 else "mixed"
    return Extraction(pages, status, method, None)

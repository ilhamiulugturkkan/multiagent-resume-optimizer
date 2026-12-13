import subprocess
from dataclasses import dataclass
from pathlib import Path

import pymupdf

OCR_DPI = 300  # resolution pages are rendered at before Tesseract reads them
OCR_TIMEOUT_S = 120
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_PAGES = 5


class TextExtractionError(ValueError):
    """The file could not be read as a text PDF."""


class OCRUnavailableError(RuntimeError):
    """A page needs OCR but Tesseract is not installed. A server setup problem, not bad input."""


@dataclass(frozen=True)
class ExtractedText:
    text: str
    used_ocr: bool  # True if any page was read with OCR, so the text may contain misreads


def _ocr_page(page: pymupdf.Page) -> str:
    """OCR one page with the tesseract binary, on a grayscale render.

    Not PyMuPDF's get_textpage_ocr: it dropped the large name heading on 7 of 14 image
    resumes, while tesseract's default page segmentation (--psm 3) keeps it and reads
    columns one after another. Grayscale keeps dark text on tinted header bands.
    """
    png = page.get_pixmap(dpi=OCR_DPI, colorspace=pymupdf.csGRAY).tobytes("png")
    try:
        result = subprocess.run(["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "3"],
                                input=png, capture_output=True, check=True,
                                timeout=OCR_TIMEOUT_S)
    except (FileNotFoundError, subprocess.CalledProcessError) as e:
        detail = e.stderr.decode(errors="replace").strip() if isinstance(e, subprocess.CalledProcessError) else ""
        raise OCRUnavailableError(
            "This PDF needs OCR, but Tesseract is not available. "
            "Install it (macOS: brew install tesseract; Ubuntu: apt-get install tesseract-ocr)."
            + (f" Tesseract said: {detail}" if detail else "")
        ) from e
    return result.stdout.decode("utf-8", errors="replace").strip()


def _page_text(page: pymupdf.Page) -> tuple[str, bool]:
    text = page.get_text(sort=True).strip()
    if text or not page.get_images():
        return text, False
    return _ocr_page(page), True


LINKS_HEADING = "Links embedded in the PDF:"


def _url_key(url: str) -> str:
    """A URL without scheme, www. and trailing slash, lowercased, for comparing."""
    key = url.strip().lower()
    for prefix in ("https://", "http://", "mailto:", "www."):
        key = key.removeprefix(prefix)
    return key.rstrip("/")


def _hidden_links(doc: pymupdf.Document, visible_text: str) -> list[str]:
    """URLs of clickable links whose address is not written in the visible text, such
    as a "LinkedIn" label that links to the profile. Image-only PDFs have none."""
    visible = visible_text.lower().replace("www.", "")
    urls: list[str] = []
    for page in doc:
        for link in page.get_links():
            url = (link.get("uri") or "").strip()
            if url and _url_key(url) not in visible and url not in urls:
                urls.append(url)
    return urls


def extract_pdf_text(source: str | Path | bytes) -> ExtractedText:

    # First size check
    size = len(source) if isinstance(source, bytes) else Path(source).stat().st_size
    if size > MAX_FILE_BYTES:
        raise TextExtractionError(
            f"File is {size / 1024 / 1024:.1f} MB; the limit is {MAX_FILE_BYTES // 1024 // 1024} MB.")

    # open the file
    try:
        if isinstance(source, bytes):
            doc = pymupdf.open(stream=source, filetype="pdf")
        else:
            doc = pymupdf.open(Path(source), filetype="pdf")
    except (pymupdf.FileDataError, pymupdf.EmptyFileError) as e:
        raise TextExtractionError(f"Not a readable PDF: {e}") from e

    with doc:
        if doc.needs_pass:
            raise TextExtractionError("PDF is password protected.")
        if doc.page_count > MAX_PAGES: # page limit
            raise TextExtractionError(
                f"PDF has {doc.page_count} pages; the limit is {MAX_PAGES}.")
        pages = [_page_text(page) for page in doc]
        text = "\n\n".join(t for t, _ in pages if t)
        links = _hidden_links(doc, text)

    if not text:
        raise TextExtractionError("PDF has no readable text, even after OCR.")
    if links:
        text += f"\n\n{LINKS_HEADING}\n" + "\n".join(links)
    return ExtractedText(text=text, used_ocr=any(ocr for t, ocr in pages if t))

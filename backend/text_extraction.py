import logging
import math
import multiprocessing
import os
import resource
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from backend.clean import clean_text

logger = logging.getLogger(__name__)

OCR_DPI = 300  # resolution pages are rendered at before Tesseract reads them
OCR_TIMEOUT_S = 120
MAX_OCR_PIXELS = 25_000_000  # ~3 Letter pages at 300 DPI: one render stays near 25 MB
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_PAGES = 5
MAX_TEXT_CHARS = 60_000  # a dense 5-page resume is ~25,000; tiny fonts can hide millions, all billed
# The isolated reader: a crafted PDF can make MuPDF use gigabytes or never finish
CHILD_MEMORY_BYTES = 1024 * 2**20
EXTRACTION_TIMEOUT_S = 180
TOO_COMPLEX = "This PDF is too large or complex to read. Try exporting it again."
TOO_SLOW = "Reading this PDF took too long. Try exporting it again."


class TextExtractionError(ValueError):
    """The file could not be read as a text PDF."""


class OCRUnavailableError(RuntimeError):
    """A page needs OCR but Tesseract is not installed. A server setup problem, not bad input."""


@dataclass(frozen=True)
class ExtractedText:
    text: str
    used_ocr: bool  # True if any page was read with OCR, so the text may contain misreads


def _ocr_dpi(page: pymupdf.Page) -> int:
    """OCR_DPI, lowered for oversized pages: a PDF page can be 200 inches square."""
    square_inches = page.rect.width * page.rect.height / 72**2
    if square_inches <= 0:
        return OCR_DPI
    return max(1, min(OCR_DPI, int(math.sqrt(MAX_OCR_PIXELS / square_inches))))


def _ocr_page(page: pymupdf.Page) -> str:
    """OCR one page with the tesseract binary, on a grayscale render.

    Not PyMuPDF's get_textpage_ocr: it dropped the large name heading on 7 of 14 image
    resumes, while tesseract's default page segmentation (--psm 3) keeps it and reads
    columns one after another. Grayscale keeps dark text on tinted header bands.
    """
    png = page.get_pixmap(dpi=_ocr_dpi(page), colorspace=pymupdf.csGRAY).tobytes("png")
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
        raise TextExtractionError("Not a readable PDF.") from e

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
    if len(text) > MAX_TEXT_CHARS:
        raise TextExtractionError(f"The PDF has too much text ({len(text):,} characters; "
                                  f"the limit is {MAX_TEXT_CHARS:,}).")
    return ExtractedText(text=clean_text(text), used_ocr=any(ocr for t, ocr in pages if t))


def _extract_in_child(source: str | Path | bytes, conn, memory_bytes: int) -> None:
    os.setpgrp()  # its own process group, so a kill also reaches tesseract
    if sys.platform == "linux":  # macOS doesn't enforce address-space limits
        resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
    try:
        result = ("ok", extract_pdf_text(source))
    except (TextExtractionError, OCRUnavailableError) as e:
        result = ("error", e)
    except BaseException as e:  # MemoryError or a MuPDF failure: the file, most likely
        result = ("crash", type(e).__name__)
    try:
        conn.send(result)
    except Exception:
        pass  # the parent sees the pipe close: a crash


def _stop(child) -> None:
    if child.is_alive():
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):  # before setpgrp ran
            child.kill()
    child.join()


def extract_pdf_text_isolated(source: str | Path | bytes, memory_bytes: int = CHILD_MEMORY_BYTES,
                              timeout_s: float = EXTRACTION_TIMEOUT_S) -> ExtractedText:
    """extract_pdf_text in a child process with a memory cap and a time limit, for files
    from users. A malicious PDF then fails its own run instead of taking down the server."""
    ctx = multiprocessing.get_context("spawn")  # not fork: the server has threads
    receive, send = ctx.Pipe(duplex=False)
    child = ctx.Process(target=_extract_in_child, args=(source, send, memory_bytes),
                        daemon=True)
    child.start()
    send.close()  # else recv() never sees EOF when the child dies
    try:
        kind, value = receive.recv() if receive.poll(timeout_s) else ("timeout", None)
    except EOFError:  # died without answering: hit the memory cap, or crashed in C
        kind, value = "crash", None
    finally:
        _stop(child)
        receive.close()
    if kind == "ok":
        return value
    if kind == "error":
        raise value
    logger.warning("pdf extraction failed", extra={
        "reason": kind, "detail": value, "exitcode": child.exitcode})
    raise TextExtractionError(TOO_SLOW if kind == "timeout" else TOO_COMPLEX)

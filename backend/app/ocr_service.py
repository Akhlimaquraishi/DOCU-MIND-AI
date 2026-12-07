"""Optional local OCR using PyMuPDF's Tesseract-backed OCR support."""

import shutil
from typing import Any

import pymupdf


class OCRUnavailable(RuntimeError):
    pass


def page_needs_ocr(page: pymupdf.Page) -> bool:
    """Only OCR pages that have almost no selectable text and embedded images."""
    text = page.get_text("text").strip()
    if len(text) >= 32:
        return False
    try:
        return bool(page.get_images(full=True))
    except Exception:
        return False


def ocr_page(page: pymupdf.Page, language: str = "eng") -> str:
    if not shutil.which("tesseract"):
        raise OCRUnavailable(
            "Tesseract OCR is not installed or is not on PATH. Install the Windows Tesseract OCR engine and restart FastAPI."
        )
    try:
        text_page = page.get_textpage_ocr(language=language, dpi=200, full=True)
        return page.get_text(textpage=text_page).strip()
    except Exception as error:
        raise RuntimeError(f"Tesseract could not OCR this page: {error}") from error


def process_pages(pdf_path: str, existing_pages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str, str | None]:
    """OCR image-only pages, preserve page numbering, and return overall OCR state."""
    try:
        with pymupdf.open(pdf_path) as pdf:
            processed = []
            statuses = []
            for index, page in enumerate(pdf, start=1):
                text = page.get_text("text").strip()
                if page_needs_ocr(page):
                    try:
                        text = ocr_page(page)
                        page_status = "complete" if text else "empty"
                    except OCRUnavailable as error:
                        page_status = "unavailable"
                        statuses.append(str(error))
                    except RuntimeError as error:
                        page_status = "failed"
                        statuses.append(str(error))
                else:
                    page_status = "not_needed"
                processed.append({"page_number": index, "text": text, "ocr_status": page_status})
                if page_status in {"complete", "unavailable", "failed"}:
                    statuses.append(page_status)
    except Exception as error:
        return existing_pages, "failed", f"Could not reopen PDF for OCR: {error}"

    if "failed" in statuses:
        return processed, "failed", next((item for item in statuses if item not in {"failed","complete","unavailable"}), "One or more pages could not be OCR-processed.")
    if "unavailable" in statuses:
        return processed, "unavailable", next((item for item in statuses if item not in {"unavailable","complete"}), "Tesseract OCR is unavailable.")
    if "complete" in statuses:
        return processed, "complete", None
    return processed, "not_needed", None

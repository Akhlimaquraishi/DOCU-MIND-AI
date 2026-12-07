"""PDF validation, safe storage, and text extraction."""

import hashlib
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pymupdf
from fastapi import HTTPException, UploadFile

from .database import (
    find_document_by_hash,
    get_document_for_chat,
    get_document_page_texts,
    insert_document,
    record_activity,
    save_document_index,
    update_document_extraction,
)
from .ocr_service import process_pages
from .rag_service import EMBEDDING_MODEL, RAGError, index_document


BACKEND_DIR = Path(__file__).resolve().parents[1]
UPLOAD_DIR = Path(os.getenv("DOCUMIND_UPLOAD_DIR", str(BACKEND_DIR / "uploads"))).resolve()
MAX_UPLOAD_BYTES = 150 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024


async def process_pdf_upload(upload: UploadFile, user_id: str) -> dict[str, object]:
    original_name = Path(upload.filename or "document.pdf").name
    if Path(original_name).suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail="Please select a PDF file.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    document_id = str(uuid.uuid4())
    temporary_path = UPLOAD_DIR / f".{document_id}.upload"
    stored_filename = f"{document_id}.pdf"
    stored_path = UPLOAD_DIR / stored_filename
    total_bytes = 0
    header = bytearray()
    digest = hashlib.sha256()

    try:
        with temporary_path.open("wb") as destination:
            while chunk := await upload.read(CHUNK_BYTES):
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="PDF files must be 150 MB or smaller.",
                    )
                if len(header) < 1024:
                    header.extend(chunk[: 1024 - len(header)])
                digest.update(chunk)
                destination.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="The selected PDF is empty.")
        if b"%PDF-" not in header:
            raise HTTPException(
                status_code=400,
                detail="The selected file is not a valid PDF.",
            )

        duplicate = find_document_by_hash(digest.hexdigest(), user_id)
        if duplicate:
            raise HTTPException(
                status_code=409,
                detail="This file has already been uploaded to DocuMind AI.",
            )

        try:
            with pymupdf.open(temporary_path) as pdf:
                if pdf.needs_pass:
                    raise HTTPException(
                        status_code=400,
                        detail="Password-protected PDFs are not supported yet.",
                    )
                page_count = pdf.page_count
                page_texts = [page.get_text() for page in pdf]
                extracted_text = "\n\n".join(page_texts)
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(
                status_code=400,
                detail="The PDF could not be opened. It may be damaged or incomplete.",
            ) from error

        status = "processing"
        status_message = (
            None
            if extracted_text.strip()
            else "Checking image-only pages for local OCR."
        )
        temporary_path.replace(stored_path)
        record = {
            "id": document_id,
            "filename": original_name,
            "stored_filename": stored_filename,
            "file_size": total_bytes,
            "page_count": page_count,
            "extracted_text": extracted_text,
            "text_length": len(extracted_text),
            "status": status,
            "status_message": status_message,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "sha256": digest.hexdigest(),
            "user_id": user_id,
            "ocr_status": "pending",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            insert_document(record)
        except Exception:
            stored_path.unlink(missing_ok=True)
            raise

        pages = [
            {"page_number": page_number, "text": text, "ocr_status": "pending"}
            for page_number, text in enumerate(page_texts, start=1)
        ]
        save_document_index(document_id, [], [], EMBEDDING_MODEL, digest.hexdigest(), None, "processing")
        from .database import save_document_pages
        save_document_pages(document_id, pages)
        record_activity(user_id, "document_uploaded", original_name, document_id)
        return {
            **{key: value for key, value in record.items() if key != "extracted_text"},
            "index_status": "processing",
            "index_chunk_count": 0,
            "index_error": None,
        }
    finally:
        temporary_path.unlink(missing_ok=True)
        await upload.close()


def process_uploaded_document(document_id: str) -> None:
    """Background OCR and RAG indexing for one already-saved PDF."""
    document = get_document_for_chat(document_id)
    if not document:
        return
    path = UPLOAD_DIR / str(document["stored_filename"])
    if not path.is_file():
        # Keep the SQLite extraction and the last usable index intact when the
        # source file has gone missing; an explicit re-index cannot recover it.
        from .database import update_document_message
        update_document_message(document_id, "The original PDF is missing; stored extraction and index were preserved.")
        return
    pages = get_document_page_texts(document_id)
    pages, ocr_status, ocr_message = process_pages(str(path), pages)
    full_text = "\n\n".join(str(page.get("text") or "") for page in pages)
    status = "ready" if full_text.strip() else ("needs_ocr" if ocr_status in {"unavailable","failed"} else "empty")
    message = ocr_message if ocr_status in {"unavailable","failed"} else None
    update_document_extraction(document_id, pages, status, message, ocr_status)
    refreshed = dict(document)
    refreshed["extracted_text"] = full_text
    try:
        index_info = index_document(refreshed, pages)
        if index_info["status"] == "empty" and status == "empty":
            message = "No extractable text was found on this PDF."
    except RAGError as error:
        message = str(error)
        index_info = {"status": "failed"}
    if message:
        from .database import update_document_message
        update_document_message(document_id, message)
    record_activity(document.get("user_id"), "document_processed", f"OCR: {ocr_status}; index: {index_info['status']}", document_id)

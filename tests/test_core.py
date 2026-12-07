"""Fast, local checks using a temporary SQLite file only."""

import asyncio
import base64
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from fastapi import HTTPException, UploadFile

from backend.app import database
from backend.app.auth_service import hash_password, verify_password
from backend.app import ollama_service, pdf_service, rag_service
from backend.app import main as api_main
from backend.app.rag_service import chunks_for_pages


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="documind-test-")
        self.original_database = database.DATABASE_PATH
        self.original_upload_dir = pdf_service.UPLOAD_DIR
        database.DATABASE_PATH = Path(self.temp_dir.name) / "test.sqlite3"
        pdf_service.UPLOAD_DIR = Path(self.temp_dir.name) / "uploads"
        database.initialize_database()

    def tearDown(self):
        database.DATABASE_PATH = self.original_database
        pdf_service.UPLOAD_DIR = self.original_upload_dir
        self.temp_dir.cleanup()

    def make_user(self, user_id, email):
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        database.create_user({
            "id": user_id, "email": email, "full_name": "Sample User",
            "job_title": "", "organization": "", "password_hash": "test-only",
            "preferences_json": "{}", "created_at": now, "updated_at": now,
        })

    def make_document(self, document_id, user_id, filename="sample.pdf"):
        database.insert_document({
            "id": document_id, "filename": filename, "stored_filename": f"{document_id}.pdf",
            "file_size": 123, "page_count": 2, "extracted_text": "Example text",
            "text_length": 12, "status": "ready", "status_message": None,
            "created_at": "2026-01-01T00:00:00+00:00", "sha256": document_id,
            "user_id": user_id, "ocr_status": "not_needed", "updated_at": "2026-01-01T00:00:00+00:00",
        })

    def test_password_hash_is_salted_and_verified(self):
        first = hash_password("correct horse battery staple")
        second = hash_password("correct horse battery staple")
        self.assertNotEqual(first, second)
        self.assertTrue(verify_password("correct horse battery staple", first))
        self.assertFalse(verify_password("wrong password", first))

    def test_document_rows_and_conversations_are_scoped(self):
        self.make_user("user-a", "a@example.test")
        self.make_user("user-b", "b@example.test")
        self.make_document("doc-a", "user-a")
        self.make_document("doc-b", "user-b", "private.pdf")
        self.assertEqual([row["id"] for row in database.list_documents("user-a")], ["doc-a"])
        conversation = database.create_conversation("user-a", "Test chat", ["doc-a"])
        database.add_conversation_message(conversation["id"], "assistant", "Reply", [{"page_number": 1}])
        self.assertEqual(database.get_conversation(conversation["id"], "user-b"), None)
        self.assertEqual(database.get_conversation_messages(conversation["id"])[0]["citations"][0]["page_number"], 1)

    def test_chunking_keeps_page_numbers_and_overlap(self):
        source = " ".join(f"Sentence {index} provides reliable evidence." for index in range(100))
        chunks = chunks_for_pages([{"page_number": 4, "text": source}, {"page_number": 5, "text": "Second page evidence."}])
        self.assertGreater(len(chunks), 2)
        self.assertTrue(all(chunk["page_number"] in (4, 5) for chunk in chunks))
        self.assertEqual(chunks[-1]["page_number"], 5)

    def test_upload_extracts_pdf_text_and_rejects_invalid_or_duplicate_files(self):
        self.make_user("user-a", "a@example.test")
        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_text((72, 72), "Candidate completed a Diploma in Engineering.")
        content = pdf.tobytes()
        pdf.close()

        async def upload(name, body):
            return await pdf_service.process_pdf_upload(UploadFile(filename=name, file=io.BytesIO(body)), "user-a")

        result = asyncio.run(upload("cv.pdf", content))
        record = database.get_document_for_chat(str(result["id"]), "user-a")
        self.assertIn("Diploma in Engineering", record["extracted_text"])
        self.assertEqual(record["page_count"], 1)
        with self.assertRaises(HTTPException) as invalid:
            asyncio.run(upload("wrong.pdf", b"not a pdf"))
        self.assertEqual(invalid.exception.status_code, 400)
        with self.assertRaises(HTTPException) as duplicate:
            asyncio.run(upload("copy.pdf", content))
        self.assertEqual(duplicate.exception.status_code, 409)
        self.make_user("user-b", "b@example.test")
        second_tenant_copy = asyncio.run(pdf_service.process_pdf_upload(
            UploadFile(filename="same-content.pdf", file=io.BytesIO(content)), "user-b"
        ))
        self.assertNotEqual(result["id"], second_tenant_copy["id"])
        self.assertEqual(len(database.list_documents("user-b")), 1)

    def test_rag_index_persists_vectors_and_uses_selected_document_chunks(self):
        self.make_user("user-a", "a@example.test")
        self.make_document("doc-a", "user-a")
        pages = [{"page_number": 1, "text": "Diploma engineering experience."}]
        doc = {"id": "doc-a", "extracted_text": pages[0]["text"]}
        with patch.object(rag_service, "_post_embed", return_value=[[1.0, 0.0]]) as embed:
            result = rag_service.index_document(doc, pages)
            self.assertEqual(result["status"], "ready")
            self.assertEqual(len(database.get_document_chunks("doc-a")), 1)
            hits = rag_service.retrieve_chunks(doc, pages, "Diploma")
            self.assertEqual(hits[0]["page_number"], 1)
            self.assertEqual(embed.call_count, 2)  # index once and embed the query once
        self.assertEqual(database.get_index_state("doc-a")["status"], "ready")

    def test_citations_are_validated_against_retrieved_document_pages(self):
        evidence = [{"document_id": "doc-a", "filename": "cv.pdf", "page_number": 2, "text": "Source evidence"}]
        response = {"message": {"content": json.dumps({
            "answer": "Supported answer.",
            "citations": [
                {"document_id": "doc-a", "page_number": 2},
                {"document_id": "doc-a", "page_number": 99},
                {"document_id": "doc-other", "page_number": 2},
            ],
        })}}
        with patch.object(ollama_service, "_post_json", return_value=response):
            result = ollama_service.ask_with_evidence("Question", evidence, [])
        self.assertEqual(result["citations"], [{"document_id": "doc-a", "filename": "cv.pdf", "page_number": 2}])

    def test_clear_absence_answer_has_no_page_citation(self):
        evidence = [{"document_id": "doc-a", "filename": "cv.pdf", "page_number": 1, "text": "Work history."}]
        response = {"message": {"content": json.dumps({
            "answer": "The CV does not contain any information about a stated salary.",
            "citations": [{"document_id": "doc-a", "page_number": 1}],
        })}}
        with patch.object(ollama_service, "_post_json", return_value=response):
            result = ollama_service.ask_with_evidence("What is the salary?", evidence, [])
        self.assertEqual(result["citations"], [])

    def test_delete_document_cascades_chunks_index_and_pages(self):
        self.make_user("user-a", "a@example.test")
        self.make_document("doc-a", "user-a")
        database.save_document_pages("doc-a", [{"page_number": 1, "text": "page text"}])
        database.save_document_index("doc-a", [{"page_number": 1, "text": "chunk"}], [b"vec"], "test", "hash", None, "ready")
        deleted = database.delete_document_record("doc-a", "user-a")
        self.assertEqual(deleted["id"], "doc-a")
        self.assertEqual(database.get_document_chunks("doc-a"), [])
        self.assertIsNone(database.get_index_state("doc-a"))
        self.assertEqual(database.get_document_page_texts("doc-a"), [])

    def test_dashboard_statistics_are_derived_from_database(self):
        self.make_user("user-a", "a@example.test")
        self.make_document("doc-a", "user-a")
        database.save_document_index("doc-a", [], [], "test", "hash", None, "ready")
        result = database.document_stats("user-a")
        self.assertEqual(result["total_documents"], 1)
        self.assertEqual(result["processed_documents"], 1)
        self.assertEqual(result["total_pages"], 2)

    def test_database_health_check_succeeds_on_initialized_test_database(self):
        self.assertTrue(database.database_health_check())

    def test_summary_generation_uses_source_text_prompt(self):
        response = {"message": {"content": "A source-grounded summary."}}
        with patch.object(ollama_service, "_post_json", return_value=response) as post:
            result = ollama_service.generate_insight("short_summary", "cv.pdf", "Actual source phrase")
        self.assertEqual(result, "A source-grounded summary.")
        self.assertIn("Actual source phrase", post.call_args.args[1]["messages"][1]["content"])

    def test_long_summaries_are_batched_instead_of_silently_truncated(self):
        response = {"message": {"content": "Section findings."}}
        with patch.object(ollama_service, "_post_json", return_value=response) as post:
            result = ollama_service.generate_insight("short_summary", "large.pdf", "A" * 20000 + "B" * 4001)
        self.assertEqual(result, "Section findings.")
        self.assertEqual(post.call_count, 3)
        self.assertIn("Only retain facts present", post.call_args_list[-1].args[1]["messages"][1]["content"])

    def test_scanned_page_reports_ocr_unavailable_without_tesseract(self):
        pdf = pymupdf.open()
        page = pdf.new_page()
        one_pixel_png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jxioAAAAASUVORK5CYII=")
        page.insert_image(page.rect, stream=one_pixel_png)
        file_path = Path(self.temp_dir.name) / "scan.pdf"
        pdf.save(file_path)
        pdf.close()
        with patch.object(pdf_service, "UPLOAD_DIR", Path(self.temp_dir.name) / "uploads"), patch("backend.app.ocr_service.shutil.which", return_value=None):
            from backend.app.ocr_service import process_pages
            pages, state, message = process_pages(str(file_path), [{"page_number": 1, "text": "", "ocr_status": "pending"}])
        self.assertEqual(state, "unavailable")
        self.assertEqual(pages[0]["page_number"], 1)
        self.assertIn("Tesseract", message)

    def test_production_configuration_fails_closed(self):
        with patch.object(api_main, "APP_ENV", "production"), \
             patch.object(api_main, "DEBUG_ENABLED", False), \
             patch.object(api_main, "COOKIE_SECURE", False), \
             patch.object(api_main, "REGISTRATION_ENABLED", False), \
             patch.object(api_main, "allowed_origins", ["https://docs.example.org"]), \
             patch.dict(os.environ, {"DOCUMIND_DATABASE_PATH": "/data/documind.db", "DOCUMIND_UPLOAD_DIR": "/uploads"}):
            with self.assertRaisesRegex(RuntimeError, "COOKIE_SECURE"):
                api_main._validate_runtime_configuration()

    def test_production_configuration_requires_secure_origins_and_closed_registration(self):
        common = (
            patch.object(api_main, "APP_ENV", "production"),
            patch.object(api_main, "DEBUG_ENABLED", False),
            patch.object(api_main, "COOKIE_SECURE", True),
            patch.dict(os.environ, {"DOCUMIND_DATABASE_PATH": "/data/documind.db", "DOCUMIND_UPLOAD_DIR": "/uploads"}),
        )
        with common[0], common[1], common[2], \
             patch.object(api_main, "REGISTRATION_ENABLED", True), \
             patch.object(api_main, "allowed_origins", ["https://docs.example.org"]), common[3]:
            with self.assertRaisesRegex(RuntimeError, "registration"):
                api_main._validate_runtime_configuration()
        with patch.object(api_main, "APP_ENV", "production"), \
             patch.object(api_main, "DEBUG_ENABLED", False), \
             patch.object(api_main, "COOKIE_SECURE", True), \
             patch.object(api_main, "REGISTRATION_ENABLED", False), \
             patch.object(api_main, "allowed_origins", ["http://example.org"]), \
             patch.dict(os.environ, {"DOCUMIND_DATABASE_PATH": "/data/documind.db", "DOCUMIND_UPLOAD_DIR": "/uploads"}):
            with self.assertRaisesRegex(RuntimeError, "HTTPS"):
                api_main._validate_runtime_configuration()

    def test_production_configuration_rejects_debug_and_missing_persistent_paths(self):
        with patch.object(api_main, "APP_ENV", "production"), \
             patch.object(api_main, "DEBUG_ENABLED", True), \
             patch.object(api_main, "COOKIE_SECURE", True), \
             patch.object(api_main, "REGISTRATION_ENABLED", False), \
             patch.object(api_main, "allowed_origins", ["https://docs.example.org"]), \
             patch.dict(os.environ, {"DOCUMIND_DATABASE_PATH": "/data/documind.db", "DOCUMIND_UPLOAD_DIR": "/uploads"}):
            with self.assertRaisesRegex(RuntimeError, "DEBUG"):
                api_main._validate_runtime_configuration()
        with patch.object(api_main, "APP_ENV", "production"), \
             patch.object(api_main, "DEBUG_ENABLED", False), \
             patch.object(api_main, "COOKIE_SECURE", True), \
             patch.object(api_main, "REGISTRATION_ENABLED", False), \
             patch.object(api_main, "allowed_origins", ["https://docs.example.org"]), \
             patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DOCUMIND_DATABASE_PATH", None)
            os.environ.pop("DOCUMIND_UPLOAD_DIR", None)
            with self.assertRaisesRegex(RuntimeError, "persistent"):
                api_main._validate_runtime_configuration()

    def test_action_rate_limiter_rejects_requests_over_limit(self):
        key = f"test-rate:{self.temp_dir.name}"
        api_main._enforce_rate_limit(key, 1, 60, "limited")
        with self.assertRaises(HTTPException) as limited:
            api_main._enforce_rate_limit(key, 1, 60, "limited")
        self.assertEqual(limited.exception.status_code, 429)


if __name__ == "__main__":
    unittest.main()

"""DocuMind AI FastAPI application with tenant-scoped document intelligence."""

import json
import os
import time
from contextlib import asynccontextmanager
from collections import defaultdict, deque
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.parse import urlsplit

from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import database
from .auth_service import (
    COOKIE_SECURE, clear_session_cookie, current_user, hash_password, login_user, logout,
    register_user, set_session_cookie, verify_password,
)
from .database import (
    add_conversation_message, clear_conversation, conversation_history,
    count_documents, count_filtered_documents, create_conversation, delete_conversation, delete_document_record,
    document_stats, get_conversation, get_conversation_messages,
    get_document_for_chat, get_document_page_texts, get_index_state,
    get_insight, get_user, list_conversations, list_documents, recent_activities,
    record_activity, save_document_index, save_insight, update_conversation,
    set_index_status, update_password, update_preferences, update_user,
)
from .ollama_service import (
    OLLAMA_MODEL, ask_with_evidence, document_page_texts as legacy_document_pages,
    generate_insight, ollama_status,
)
from .pdf_service import (
    BACKEND_DIR, UPLOAD_DIR, process_pdf_upload, process_uploaded_document,
)
from .rag_service import EMBEDDING_MODEL, RAGError, embedding_model_status, retrieve_chunks


PROJECT_DIR = Path(__file__).resolve().parents[2]
PAGE_FOLDERS = (
    "main_dashboard", "document_library", "pdf_upload", "ai_document_chat",
    "document_details", "login_and_sign_up", "settings_and_user_profile",
)
MAX_SELECTED_DOCUMENTS = 10
_RATE_ATTEMPTS: dict[str, deque[float]] = defaultdict(deque)
_RATE_LOCK = Lock()
APP_ENV = os.getenv("DOCUMIND_ENV", "development").strip().lower()
DEBUG_ENABLED = os.getenv("DOCUMIND_DEBUG", "false").strip().lower() == "true"
REGISTRATION_ENABLED = os.getenv(
    "DOCUMIND_ALLOW_REGISTRATION", "false" if APP_ENV == "production" else "true"
).strip().lower() == "true"


@asynccontextmanager
async def lifespan(_: FastAPI):
    _validate_runtime_configuration()
    database.initialize_database()
    yield


app = FastAPI(
    title="DocuMind AI", version="0.2.0", lifespan=lifespan, debug=DEBUG_ENABLED,
    docs_url=None if APP_ENV == "production" else "/docs",
    redoc_url=None if APP_ENV == "production" else "/redoc",
    openapi_url=None if APP_ENV == "production" else "/openapi.json",
)
allowed_origins = [origin.strip() for origin in os.getenv(
    "DOCUMIND_CORS_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000"
).split(",") if origin.strip()]


def _validate_runtime_configuration() -> None:
    if APP_ENV not in {"development", "production"}:
        raise RuntimeError("DOCUMIND_ENV must be 'development' or 'production'.")
    if APP_ENV != "production":
        return
    if DEBUG_ENABLED:
        raise RuntimeError("DOCUMIND_DEBUG must be false in production.")
    if not COOKIE_SECURE:
        raise RuntimeError("DOCUMIND_COOKIE_SECURE=true is required in production (HTTPS only).")
    if REGISTRATION_ENABLED:
        raise RuntimeError("Disable public registration in production after the first account is created.")
    if not allowed_origins or any(
        origin == "*"
        or urlsplit(origin).scheme != "https"
        or not urlsplit(origin).hostname
        or urlsplit(origin).hostname.casefold() in {"localhost", "127.0.0.1", "::1"}
        for origin in allowed_origins
    ):
        raise RuntimeError("Production CORS must list only the exact HTTPS frontend origins.")
    if not os.getenv("DOCUMIND_DATABASE_PATH") or not os.getenv("DOCUMIND_UPLOAD_DIR"):
        raise RuntimeError("Production requires explicit persistent DOCUMIND_DATABASE_PATH and DOCUMIND_UPLOAD_DIR paths.")


def _enforce_rate_limit(key: str, limit: int, window_seconds: int, detail: str) -> None:
    now = time.monotonic()
    with _RATE_LOCK:
        attempts = _RATE_ATTEMPTS[key]
        cutoff = now - window_seconds
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()
        if len(attempts) >= limit:
            raise HTTPException(status_code=429, detail=detail)
        attempts.append(now)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Requested-With"],
)


@app.get("/", include_in_schema=False)
def app_home() -> RedirectResponse:
    return RedirectResponse(url="/login_and_sign_up/code.html", status_code=307)


class AuthPayload(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    remember_me: bool = True


class RegisterPayload(AuthPayload):
    full_name: str = Field(min_length=2, max_length=100)
    job_title: str = Field(default="", max_length=100)
    organization: str = Field(default="", max_length=120)


class ProfilePayload(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    job_title: str = Field(default="", max_length=100)
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        import re
        email = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("Enter a valid email address.")
        return email


class PasswordPayload(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class PreferencesPayload(BaseModel):
    strict_citations: bool = True
    auto_scroll: bool = True
    theme: str = "dark"
    language: str = "en"

    @field_validator("theme")
    @classmethod
    def valid_theme(cls, value: str) -> str:
        if value not in {"dark", "light", "system"}:
            raise ValueError("Theme must be dark, light, or system.")
        return value


class ChatQuestion(BaseModel):
    document_id: str | None = Field(default=None, max_length=100)
    document_ids: list[str] = Field(default_factory=list, max_length=MAX_SELECTED_DOCUMENTS)
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=100)

    @field_validator("document_ids")
    @classmethod
    def unique_documents(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(value for value in values if value))


class ConversationPayload(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=120)
    document_ids: list[str] = Field(default_factory=list, max_length=MAX_SELECTED_DOCUMENTS)


class RenamePayload(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class InsightPayload(BaseModel):
    kind: str = Field(default="short_summary", max_length=40)
    refresh: bool = False


def _user_id(user: dict[str, Any]) -> str:
    return str(user["id"])


def _require_document(document_id: str, user: dict[str, Any]) -> dict[str, Any]:
    document = get_document_for_chat(document_id, _user_id(user))
    if document is None:
        # Same response for missing and foreign-owned IDs to avoid information leaks.
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


def _pages_for(document: dict[str, Any]) -> list[dict[str, Any]]:
    pages = get_document_page_texts(str(document["id"]))
    if pages:
        return pages
    return legacy_document_pages(document)


def _models_ready() -> dict[str, Any]:
    status = ollama_status()
    status.update(embedding_model_status(status.get("available_models", [])))
    if not status["connected"]:
        raise HTTPException(status_code=503, detail=str(status["message"]))
    if not status["model_available"]:
        raise HTTPException(status_code=503, detail=str(status["message"]))
    if not status["embedding_model_available"]:
        raise HTTPException(
            status_code=503,
            detail=f"Install the local embedding model with: ollama pull {EMBEDDING_MODEL}",
        )
    return status


@app.get("/api/health")
def health_check() -> dict[str, str]:
    if not database.database_health_check():
        raise HTTPException(status_code=503, detail="Database is unavailable.")
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=201)
def register(payload: RegisterPayload, request: Request, response: Response) -> dict[str, Any]:
    if not REGISTRATION_ENABLED:
        raise HTTPException(status_code=403, detail="Account registration is disabled by the server operator.")
    address = request.client.host if request.client else "unknown"
    _enforce_rate_limit(f"register:{address}", 5, 3600, "Too many registration attempts from this address. Try again later.")
    user = register_user(payload.email, payload.password, payload.full_name, payload.job_title, payload.organization)
    account, token = login_user(request, payload.email, payload.password)
    set_session_cookie(response, token)
    record_activity(user["id"], "account_created", "Account registered")
    return {"user": account}


@app.post("/api/auth/login")
def login(payload: AuthPayload, request: Request, response: Response) -> dict[str, Any]:
    user, token = login_user(request, payload.email, payload.password, payload.remember_me)
    set_session_cookie(response, token, payload.remember_me)
    return {"user": user}


@app.post("/api/auth/logout")
def sign_out(request: Request, response: Response, user: dict[str, Any] = Depends(current_user)) -> dict[str, str]:
    logout(request, response)
    return {"status": "signed_out"}


@app.get("/api/auth/me")
def who_am_i(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    return {"user": get_user(_user_id(user))}


@app.put("/api/auth/profile")
def save_profile(payload: ProfilePayload, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    try:
        update_user(_user_id(user), payload.full_name.strip(), payload.job_title.strip(), payload.email.strip().lower())
    except Exception as error:
        if database.get_user_by_email(payload.email.strip().lower()):
            raise HTTPException(status_code=409, detail="An account with that email already exists.") from error
        raise
    record_activity(_user_id(user), "profile_updated", "Profile information updated")
    return {"user": get_user(_user_id(user))}


@app.put("/api/auth/password")
def change_password(payload: PasswordPayload, user: dict[str, Any] = Depends(current_user)) -> dict[str, str]:
    stored = database.password_hash_for_user(_user_id(user))
    if not stored or not verify_password(payload.current_password, stored):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    update_password(_user_id(user), hash_password(payload.new_password))
    record_activity(_user_id(user), "password_changed", "Password changed")
    return {"status": "password_changed"}


@app.put("/api/auth/preferences")
def save_preferences(payload: PreferencesPayload, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    preferences = payload.model_dump()
    update_preferences(_user_id(user), preferences)
    return {"preferences": preferences}


@app.get("/api/ollama/status")
def get_ollama_status(user: dict[str, Any] = Depends(current_user)) -> dict[str, object]:
    status = ollama_status()
    status.update(embedding_model_status(status.get("available_models", [])))
    return status


@app.get("/api/documents")
def get_documents(
    response: Response,
    query: str = Query(default="", max_length=200),
    status: str = Query(default="", max_length=30),
    sort: str = Query(default="date_desc", max_length=30),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=200),
    user: dict[str, Any] = Depends(current_user),
) -> list[dict[str, object]]:
    response.headers["X-Total-Count"] = str(count_filtered_documents(_user_id(user), query, status))
    response.headers["X-Page"] = str(page)
    return list_documents(
        _user_id(user), query=query, status=status, sort=sort,
        limit=page_size, offset=(page - 1) * page_size,
    )


@app.get("/api/documents/count")
def get_document_count(user: dict[str, Any] = Depends(current_user)) -> dict[str, int]:
    return {"count": count_documents(_user_id(user))}


@app.post("/api/documents", status_code=201)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, object]:
    _enforce_rate_limit(f"upload:{_user_id(user)}", 20, 3600, "Upload limit reached. Try again later.")
    result = await process_pdf_upload(file, _user_id(user))
    background_tasks.add_task(process_uploaded_document, str(result["id"]))
    return result


@app.get("/api/documents/{document_id}/preview")
def get_document_preview(document_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, object]:
    document = _require_document(document_id, user)
    pages = _pages_for(document)
    index = get_index_state(document_id) or {}
    return {
        "id": document["id"], "filename": document["filename"],
        "file_size": document["file_size"], "created_at": document["created_at"],
        "status": document["status"], "status_message": document["status_message"],
        "ocr_status": document["ocr_status"], "page_count": document["page_count"],
        "text_length": document["text_length"], "preview_text": document["extracted_text"],
        "pages": pages, "page_references_available": bool(pages),
        "index_status": index.get("status", "pending"),
        "index_error": index.get("error_message"), "indexed_chunks": index.get("chunk_count", 0),
    }


@app.get("/api/documents/{document_id}/download")
def download_document(document_id: str, user: dict[str, Any] = Depends(current_user)) -> FileResponse:
    document = _require_document(document_id, user)
    path = UPLOAD_DIR / str(document["stored_filename"])
    if not path.is_file() or path.parent.resolve() != UPLOAD_DIR.resolve():
        raise HTTPException(status_code=404, detail="The original PDF is unavailable.")
    return FileResponse(path, media_type="application/pdf", filename=str(document["filename"]))


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, str]:
    removed = delete_document_record(document_id, _user_id(user))
    if not removed:
        raise HTTPException(status_code=404, detail="Document not found.")
    path = UPLOAD_DIR / str(removed["stored_filename"])
    if path.parent.resolve() == UPLOAD_DIR.resolve():
        path.unlink(missing_ok=True)
    record_activity(_user_id(user), "document_deleted", removed["filename"])
    return {"status": "deleted", "document_id": document_id}


@app.post("/api/documents/{document_id}/reindex", status_code=202)
def reindex_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, str]:
    _require_document(document_id, user)
    set_index_status(document_id, "processing")
    background_tasks.add_task(process_uploaded_document, document_id)
    return {"status": "processing", "document_id": document_id}


@app.get("/api/documents/{document_id}/details")
def document_details(document_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    document = _require_document(document_id, user)
    index = get_index_state(document_id) or {}
    return {
        **document,
        "index_status": index.get("status", "pending"),
        "index_error": index.get("error_message"),
        "indexed_chunks": int(index.get("chunk_count", 0)),
        "ocr_status": document.get("ocr_status", "not_needed"),
        "short_summary": get_insight(document_id, "short_summary"),
        "insights": {kind: get_insight(document_id, kind) for kind in (
            "key_points", "important_dates", "entities", "topics", "structured_insights"
        )},
        "related_conversations": database.related_conversations(document_id, _user_id(user)),
    }


@app.post("/api/documents/{document_id}/insights")
def document_insight(
    document_id: str, payload: InsightPayload,
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    document = _require_document(document_id, user)
    kind = payload.kind
    allowed = {"short_summary", "detailed_summary", "section_summary", "key_points", "important_dates", "entities", "topics", "structured_insights"}
    if kind not in allowed:
        raise HTTPException(status_code=422, detail="Unsupported insight type.")
    cached = get_insight(document_id, kind)
    if cached and not payload.refresh:
        return {"kind": kind, **cached, "cached": True}
    _enforce_rate_limit(f"insight:{_user_id(user)}", 20, 3600, "Insight generation limit reached. Try again later.")
    status = _models_ready()
    source_text = str(document.get("extracted_text") or "").strip()
    if not source_text:
        raise HTTPException(status_code=409, detail="This document has no extracted text to analyze.")
    try:
        content = generate_insight(kind, str(document["filename"]), source_text)
    except RuntimeError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    try:
        parsed: Any = json.loads(content) if kind in {"entities", "structured_insights"} else content
    except json.JSONDecodeError:
        parsed = content
    save_insight(document_id, kind, parsed)
    record_activity(_user_id(user), "insight_generated", kind, document_id)
    return {"kind": kind, "content": parsed, "updated_at": get_insight(document_id, kind)["updated_at"], "model": status["model"], "cached": False}


@app.get("/api/dashboard/stats")
def dashboard_stats(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    user_id = _user_id(user)
    return {
        "statistics": document_stats(user_id),
        "recent_uploads": list_documents(user_id, limit=5),
        "recent_conversations": list_conversations(user_id, limit=5),
        "activity": recent_activities(user_id, 10),
    }


@app.get("/api/conversations")
def conversations(
    page: int = Query(default=1, ge=1), page_size: int = Query(default=100, ge=1, le=200),
    user: dict[str, Any] = Depends(current_user),
) -> list[dict[str, Any]]:
    return list_conversations(_user_id(user), page_size, (page - 1) * page_size)


def _validate_document_selection(document_ids: list[str], user: dict[str, Any]) -> list[str]:
    unique = list(dict.fromkeys(document_ids))
    if len(unique) > MAX_SELECTED_DOCUMENTS:
        raise HTTPException(status_code=422, detail=f"Select no more than {MAX_SELECTED_DOCUMENTS} documents.")
    if not unique:
        raise HTTPException(status_code=422, detail="Select at least one document.")
    for identifier in unique:
        _require_document(identifier, user)
    return unique


@app.post("/api/conversations", status_code=201)
def new_conversation(payload: ConversationPayload, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    selected = _validate_document_selection(payload.document_ids, user) if payload.document_ids else []
    return create_conversation(_user_id(user), payload.title, selected)


@app.get("/api/conversations/{conversation_id}")
def conversation_detail(conversation_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    convo = get_conversation(conversation_id, _user_id(user))
    if not convo:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {**convo, "messages": get_conversation_messages(conversation_id)}


@app.patch("/api/conversations/{conversation_id}")
def rename_conversation(conversation_id: str, payload: RenamePayload, user: dict[str, Any] = Depends(current_user)) -> dict[str, str]:
    if not update_conversation(conversation_id, _user_id(user), title=payload.title.strip()):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"id": conversation_id, "title": payload.title.strip()}


@app.put("/api/conversations/{conversation_id}/documents")
def set_conversation_documents(conversation_id: str, payload: ConversationPayload, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    if not get_conversation(conversation_id, _user_id(user)):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    selected = _validate_document_selection(payload.document_ids, user)
    update_conversation(conversation_id, _user_id(user), document_ids=selected)
    return {"document_ids": selected}


@app.delete("/api/conversations/{conversation_id}")
def remove_conversation(conversation_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, str]:
    if not delete_conversation(conversation_id, _user_id(user)):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"status": "deleted"}


@app.delete("/api/conversations/{conversation_id}/messages")
def remove_conversation_messages(conversation_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, str]:
    if not clear_conversation(conversation_id, _user_id(user)):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"status": "cleared"}


@app.post("/api/chat/ask")
def ask_document_question(request: ChatQuestion, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    _enforce_rate_limit(f"chat:{_user_id(user)}", 30, 60, "Too many chat requests. Wait a minute and try again.")
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Enter a question about the selected document.")
    selected_ids = request.document_ids or ([request.document_id] if request.document_id else [])
    if request.conversation_id and not selected_ids:
        convo = get_conversation(request.conversation_id, _user_id(user))
        if not convo:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        selected_ids = convo["document_ids"]
    selected_ids = _validate_document_selection(selected_ids, user)
    documents = [_require_document(identifier, user) for identifier in selected_ids]
    status = _models_ready()
    if request.conversation_id:
        convo = get_conversation(request.conversation_id, _user_id(user))
        if not convo:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        conversation_id = request.conversation_id
        update_conversation(conversation_id, _user_id(user), document_ids=selected_ids)
    else:
        convo = create_conversation(_user_id(user), "New conversation", selected_ids)
        conversation_id = str(convo["id"])

    history = conversation_history(conversation_id)
    query_context = " ".join(item["content"] for item in history if item["role"] == "user")[-500:]
    retrieval_query = f"{query_context} {question}".strip()
    add_conversation_message(conversation_id, "user", question)
    evidence = []
    try:
        for document in documents:
            pages = _pages_for(document)
            doc_text = str(document.get("extracted_text") or "").strip()
            if not doc_text:
                continue
            chunks = retrieve_chunks(document, pages, retrieval_query)
            for chunk in chunks:
                evidence.append({
                    **chunk, "document_id": document["id"], "filename": document["filename"],
                })
    except RAGError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    if evidence:
        try:
            result = ask_with_evidence(question, evidence, history)
        except RuntimeError as error:
            add_conversation_message(conversation_id, "assistant", f"The local model could not answer: {error}")
            raise HTTPException(status_code=502, detail=str(error)) from error
    else:
        result = {"answer": "The selected documents do not contain enough information to answer that question.", "citations": []}
    add_conversation_message(conversation_id, "assistant", result["answer"], result["citations"])
    if len(history) == 0:
        title = " ".join(question.split())[:72].rstrip(" .?!") or "New conversation"
        update_conversation(conversation_id, _user_id(user), title=title)
    record_activity(_user_id(user), "chat_question", question[:150], documents[0]["id"] if len(documents) == 1 else None)
    return {
        **result, "conversation_id": conversation_id,
        "document_ids": selected_ids, "retrieved_chunk_count": len(evidence),
        "model": status["model"],
    }


# Serve only the known page folders and shared frontend assets. Private storage stays inaccessible.
for folder in PAGE_FOLDERS:
    app.mount(f"/{folder}", StaticFiles(directory=PROJECT_DIR / folder), name=folder)
if (PROJECT_DIR / "frontend").is_dir():
    app.mount("/assets", StaticFiles(directory=PROJECT_DIR / "frontend"), name="assets")

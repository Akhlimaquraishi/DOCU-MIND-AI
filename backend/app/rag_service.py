"""Per-document semantic retrieval using Ollama embeddings and SQLite vectors."""

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

from .database import (
    get_document_chunks,
    get_index_state,
    record_index_failure,
    save_document_index,
)
from .ollama_service import OLLAMA_URL


EMBEDDING_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text").strip()
CHUNK_CHARS = 1200
CHUNK_OVERLAP = 180
TOP_K = 6
MIN_COSINE_SIMILARITY = 0.25


class RAGError(RuntimeError):
    pass


def split_page_into_chunks(text: str, page_number: int) -> list[dict[str, Any]]:
    """Split one page at paragraph/sentence boundaries, with character overlap."""
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(normalized):
        end = min(start + CHUNK_CHARS, len(normalized))
        if end < len(normalized):
            # Prefer ending at a sentence or word boundary without allowing
            # especially long sentences to exceed the configured size.
            lower_bound = start + int(CHUNK_CHARS * 0.65)
            boundary = max(
                normalized.rfind(". ", lower_bound, end),
                normalized.rfind("? ", lower_bound, end),
                normalized.rfind("! ", lower_bound, end),
                normalized.rfind(" ", lower_bound, end),
            )
            if boundary > start:
                end = boundary + 1
        chunk = normalized[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(normalized):
            break
        next_start = max(start + 1, end - CHUNK_OVERLAP)
        next_space = normalized.find(" ", next_start)
        start = next_space + 1 if next_space != -1 and next_space < end else next_start
    return [{"page_number": page_number, "text": chunk} for chunk in chunks if chunk]


def chunks_for_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Chunking each page separately ensures a chunk can never cite a different page.
    return [
        chunk
        for page in pages
        for chunk in split_page_into_chunks(str(page.get("text") or ""), int(page["page_number"]))
    ]


def _source_hash(chunks: list[dict[str, Any]]) -> str:
    payload = json.dumps(chunks, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _post_embed(inputs: list[str]) -> list[list[float]]:
    request = urllib.request.Request(
        f"{OLLAMA_URL}/api/embed",
        data=json.dumps({"model": EMBEDDING_MODEL, "input": inputs}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RAGError(
            f"Ollama embedding model '{EMBEDDING_MODEL}' is unavailable or failed: {detail[:400]}"
        ) from error
    except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        raise RAGError(f"Could not reach Ollama to create local embeddings: {error}") from error
    embeddings = payload.get("embeddings")
    if not isinstance(embeddings, list) or len(embeddings) != len(inputs):
        raise RAGError("Ollama returned an invalid embedding response.")
    return embeddings


def _numpy_module():
    try:
        import numpy as np
    except ImportError as error:
        raise RAGError("NumPy is not installed in the active Python environment.") from error
    return np


def index_document(document: dict[str, Any], pages: list[dict[str, Any]]) -> dict[str, Any]:
    """Build and persist a document-specific index only when source/model changed."""
    chunks = chunks_for_pages(pages)
    source_hash = _source_hash(chunks)
    state = get_index_state(str(document["id"]))
    if not chunks:
        save_document_index(
            str(document["id"]), [], [], EMBEDDING_MODEL, source_hash, None, "empty",
            "No selectable text was found to index.",
        )
        return {"status": "empty", "chunk_count": 0}

    if (
        state and state.get("status") == "ready"
        and state.get("embedding_model") == EMBEDDING_MODEL
        and state.get("source_hash") == source_hash
    ):
        return {"status": "ready", "chunk_count": int(state["chunk_count"])}

    try:
        np = _numpy_module()
        vectors = np.asarray(_post_embed([chunk["text"] for chunk in chunks]), dtype="float32")
        if vectors.ndim != 2 or vectors.shape[0] != len(chunks):
            raise RAGError("The embedding model returned vectors with an invalid shape.")
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if np.any(norms == 0):
            raise RAGError("The embedding model returned an empty vector.")
        vectors = vectors / norms
        vector_blobs = [vector.astype("<f4", copy=False).tobytes() for vector in vectors]
        save_document_index(
            str(document["id"]), chunks, vector_blobs, EMBEDDING_MODEL, source_hash,
            "sqlite:document_chunks.embedding", "ready", None,
        )
        return {"status": "ready", "chunk_count": len(chunks)}
    except Exception as error:
        message = str(error) or error.__class__.__name__
        record_index_failure(str(document["id"]), EMBEDDING_MODEL, source_hash, message)
        if isinstance(error, RAGError):
            raise
        raise RAGError(f"Could not index this document: {message}") from error


def retrieve_chunks(
    document: dict[str, Any], pages: list[dict[str, Any]], question: str
) -> list[dict[str, Any]]:
    chunks = chunks_for_pages(pages)
    if not chunks:
        index_document(document, pages)
        return []

    expected_hash = _source_hash(chunks)
    state = get_index_state(str(document["id"]))
    if (
        state and state.get("status") == "failed"
        and state.get("embedding_model") == EMBEDDING_MODEL
        and state.get("source_hash") == expected_hash
    ):
        raise RAGError(str(state.get("error_message") or "The previous indexing attempt failed. Re-index this document to retry."))
    valid = (
        state and state.get("status") == "ready"
        and state.get("embedding_model") == EMBEDDING_MODEL
        and state.get("source_hash") == expected_hash
        and int(state.get("chunk_count") or 0) == len(chunks)
    )
    if not valid:
        index_document(document, pages)
        state = get_index_state(str(document["id"]))
    if not state or state.get("status") != "ready":
        raise RAGError((state or {}).get("error_message") or "The document could not be indexed.")

    np = _numpy_module()
    try:
        stored = get_document_chunks(str(document["id"]))
        if len(stored) != len(chunks) or any(row.get("embedding") is None for row in stored):
            raise RAGError("Stored vector embeddings are incomplete; reindex the document.")
        vectors = [np.frombuffer(row["embedding"], dtype="<f4") for row in stored]
        if not vectors or any(vector.size != vectors[0].size for vector in vectors):
            raise RAGError("Stored vector dimensions do not match; reindex the document.")
        matrix = np.vstack(vectors)
        query_vector = np.asarray(_post_embed([question]), dtype="float32")
        if query_vector.ndim != 2 or query_vector.shape[1] != matrix.shape[1]:
            raise RAGError("The query embedding dimension does not match the document index.")
        norm = float(np.linalg.norm(query_vector[0]))
        if not norm:
            raise RAGError("The embedding model returned an empty query vector.")
        similarities = matrix @ (query_vector[0] / norm)
        positions = np.argsort(similarities)[::-1][:TOP_K]
    except RAGError:
        raise
    except Exception as error:
        raise RAGError(f"Could not search the document vector index: {error}") from error

    selected = []
    for position in positions:
        score = similarities[int(position)]
        if position < 0 or float(score) < MIN_COSINE_SIMILARITY:
            continue
        chunk = stored[int(position)]
        selected.append({
            "page_number": int(chunk["page_number"]),
            "text": chunk["content"],
            "similarity": float(score),
        })
    return selected


def embedding_model_status(available_models: list[str]) -> dict[str, Any]:
    present = any(name == EMBEDDING_MODEL or name == f"{EMBEDDING_MODEL}:latest" for name in available_models)
    return {
        "embedding_model": EMBEDDING_MODEL,
        "embedding_model_available": present,
    }

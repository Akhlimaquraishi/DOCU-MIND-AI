"""SQLite helpers for documents and their persisted RAG chunks."""

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any


BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("DOCUMIND_DATA_DIR", str(BACKEND_DIR / "data"))).resolve()
DATABASE_PATH = Path(os.getenv("DOCUMIND_DATABASE_PATH", str(DATA_DIR / "documind.db"))).resolve()


@contextmanager
def _connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def database_health_check() -> bool:
    try:
        with _connection() as connection:
            connection.execute("SELECT 1").fetchone()
        return True
    except sqlite3.Error:
        return False


def initialize_database() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _connection() as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, filename TEXT NOT NULL, stored_filename TEXT NOT NULL,
                file_size INTEGER NOT NULL, page_count INTEGER NOT NULL,
                extracted_text TEXT NOT NULL, text_length INTEGER NOT NULL,
                status TEXT NOT NULL, status_message TEXT, created_at TEXT NOT NULL,
                sha256 TEXT
            )"""
        )
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(documents)")}
        if "sha256" not in columns:
            connection.execute("ALTER TABLE documents ADD COLUMN sha256 TEXT")
        for name, declaration in {
            "user_id": "TEXT REFERENCES users(id) ON DELETE CASCADE",
            "ocr_status": "TEXT NOT NULL DEFAULT 'not_needed'",
            "updated_at": "TEXT",
        }.items():
            if name not in columns:
                connection.execute(f"ALTER TABLE documents ADD COLUMN {name} {declaration}")
        connection.execute("DROP INDEX IF EXISTS ux_documents_sha256")
        connection.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_documents_user_sha256 "
            "ON documents(user_id,sha256) WHERE sha256 IS NOT NULL AND user_id IS NOT NULL"
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS document_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                chunk_index INTEGER NOT NULL, page_number INTEGER NOT NULL,
                content TEXT NOT NULL, embedding BLOB,
                UNIQUE(document_id, chunk_index)
            )"""
        )
        chunk_columns = {row["name"] for row in connection.execute("PRAGMA table_info(document_chunks)")}
        if "embedding" not in chunk_columns:
            connection.execute("ALTER TABLE document_chunks ADD COLUMN embedding BLOB")
        connection.execute(
            """CREATE TABLE IF NOT EXISTS document_indexes (
                document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
                status TEXT NOT NULL, embedding_model TEXT NOT NULL,
                source_hash TEXT NOT NULL, chunk_count INTEGER NOT NULL DEFAULT 0,
                index_path TEXT, error_message TEXT, built_at TEXT
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS document_pages (
                document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                page_number INTEGER NOT NULL,
                extracted_text TEXT NOT NULL,
                ocr_status TEXT NOT NULL DEFAULT 'not_needed',
                PRIMARY KEY(document_id,page_number)
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                full_name TEXT NOT NULL,
                job_title TEXT NOT NULL DEFAULT '',
                organization TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL,
                preferences_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )"""
        )
        user_columns = {row["name"] for row in connection.execute("PRAGMA table_info(users)")}
        if "organization" not in user_columns:
            connection.execute("ALTER TABLE users ADD COLUMN organization TEXT NOT NULL DEFAULT ''")
        connection.execute(
            """CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                document_ids_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS conversation_messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK(role IN ('user','assistant','system')),
                content TEXT NOT NULL,
                citations_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS document_insights (
                document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                insight_type TEXT NOT NULL,
                content_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY(document_id, insight_type)
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS activities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
                document_id TEXT,
                event TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )"""
        )
        connection.execute("CREATE INDEX IF NOT EXISTS ix_documents_user_created ON documents(user_id, created_at)")
        connection.execute("CREATE INDEX IF NOT EXISTS ix_chunks_document_page ON document_chunks(document_id, page_number)")
        connection.execute("CREATE INDEX IF NOT EXISTS ix_conversations_user_updated ON conversations(user_id, updated_at)")
        connection.execute("CREATE INDEX IF NOT EXISTS ix_messages_conversation_created ON conversation_messages(conversation_id, created_at)")
        connection.execute("CREATE INDEX IF NOT EXISTS ix_activities_user_created ON activities(user_id, created_at)")
        uploads_dir = BACKEND_DIR / "uploads"
        legacy_rows = connection.execute(
            "SELECT id, stored_filename FROM documents WHERE sha256 IS NULL"
        ).fetchall()
        for row in legacy_rows:
            stored_path = uploads_dir / row["stored_filename"]
            if not stored_path.is_file():
                continue
            digest = hashlib.sha256()
            with stored_path.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(block)
            connection.execute(
                "UPDATE documents SET sha256 = ? WHERE id = ?",
                (digest.hexdigest(), row["id"]),
            )
        connection.commit()


def insert_document(document: dict[str, Any]) -> None:
    with _connection() as connection:
        connection.execute(
            """INSERT INTO documents (
                id, filename, stored_filename, file_size, page_count, extracted_text,
                text_length, status, status_message, created_at, sha256, user_id,
                ocr_status, updated_at
            ) VALUES (
                :id, :filename, :stored_filename, :file_size, :page_count,
                :extracted_text, :text_length, :status, :status_message, :created_at, :sha256,
                :user_id, :ocr_status, :updated_at
            )""",
            document,
        )


def find_document_by_hash(sha256: str, user_id: str) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT id, filename FROM documents WHERE sha256 = ? AND user_id = ?", (sha256, user_id)
        ).fetchone()
    return dict(row) if row else None


def list_documents(
    user_id: str, *, query: str = "", status: str = "", sort: str = "date_desc",
    limit: int = 100, offset: int = 0,
) -> list[dict[str, Any]]:
    sort_columns = {
        "date_desc": "d.created_at DESC", "date_asc": "d.created_at ASC",
        "name_asc": "d.filename COLLATE NOCASE ASC", "name_desc": "d.filename COLLATE NOCASE DESC",
        "size_asc": "d.file_size ASC", "size_desc": "d.file_size DESC",
    }
    where = ["d.user_id = ?"]
    params: list[Any] = [user_id]
    if query.strip():
        where.append("d.filename LIKE ? ESCAPE '\\'")
        escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        params.append(f"%{escaped}%")
    if status:
        if status == "indexed":
            where.append("i.status = 'ready'")
        elif status == "failed":
            where.append("(d.status = 'failed' OR i.status = 'failed')")
        elif status == "needs_ocr":
            where.append("d.ocr_status = 'needs_ocr'")
        elif status == "processing":
            where.append("(d.status = 'processing' OR i.status = 'processing')")
        else:
            where.append("d.status = ?")
            params.append(status)
    params.extend([max(1, min(limit, 200)), max(0, offset)])
    with _connection() as connection:
        rows = connection.execute(
            f"""SELECT d.id, d.filename, d.file_size, d.page_count, d.text_length,
                      d.status, d.status_message, d.ocr_status, d.created_at, d.updated_at,
                      COALESCE(i.status, 'pending') AS index_status,
                      i.error_message AS index_error
               FROM documents d LEFT JOIN document_indexes i ON i.document_id = d.id
               WHERE {' AND '.join(where)} ORDER BY {sort_columns.get(sort, sort_columns['date_desc'])}
               LIMIT ? OFFSET ?""",
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def count_documents(user_id: str | None = None) -> int:
    with _connection() as connection:
        if user_id is None:
            row = connection.execute("SELECT COUNT(*) FROM documents").fetchone()
        else:
            row = connection.execute("SELECT COUNT(*) FROM documents WHERE user_id = ?", (user_id,)).fetchone()
    return int(row[0])


def count_filtered_documents(user_id: str, query: str = "", status: str = "") -> int:
    where=["d.user_id=?"]
    params: list[Any]=[user_id]
    if query.strip():
        where.append("d.filename LIKE ? ESCAPE '\\'")
        escaped=query.strip().replace("\\","\\\\").replace("%","\\%").replace("_","\\_")
        params.append(f"%{escaped}%")
    if status == "indexed": where.append("i.status='ready'")
    elif status == "failed": where.append("(d.status='failed' OR i.status='failed')")
    elif status == "needs_ocr": where.append("d.ocr_status='needs_ocr'")
    elif status == "processing": where.append("(d.status='processing' OR i.status='processing')")
    elif status: where.append("d.status=?"); params.append(status)
    with _connection() as connection:
        row=connection.execute(
            f"SELECT COUNT(*) FROM documents d LEFT JOIN document_indexes i ON i.document_id=d.id WHERE {' AND '.join(where)}",
            params,
        ).fetchone()
    return int(row[0])


def get_document_for_chat(document_id: str, user_id: str | None = None) -> dict[str, Any] | None:
    with _connection() as connection:
        query = """SELECT id, filename, stored_filename, file_size, page_count, extracted_text,
                          text_length, status, status_message, ocr_status, user_id, created_at
                   FROM documents WHERE id = ?"""
        params: tuple[Any, ...] = (document_id,)
        if user_id is not None:
            query += " AND user_id = ?"
            params += (user_id,)
        row = connection.execute(query, params).fetchone()
    return dict(row) if row else None


def get_index_state(document_id: str) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM document_indexes WHERE document_id = ?", (document_id,)
        ).fetchone()
    return dict(row) if row else None


def save_document_index(
    document_id: str,
    chunks: list[dict[str, Any]],
    embeddings: list[bytes],
    embedding_model: str,
    source_hash: str,
    index_path: str | None,
    status: str,
    error_message: str | None = None,
) -> None:
    with _connection() as connection:
        connection.execute("DELETE FROM document_chunks WHERE document_id = ?", (document_id,))
        connection.executemany(
            """INSERT INTO document_chunks(document_id, chunk_index, page_number, content, embedding)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (document_id, index, int(chunk["page_number"]), chunk["text"], embeddings[index])
                for index, chunk in enumerate(chunks)
            ],
        )
        connection.execute(
            """INSERT INTO document_indexes(
                   document_id, status, embedding_model, source_hash, chunk_count,
                   index_path, error_message, built_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%fZ','now'))
               ON CONFLICT(document_id) DO UPDATE SET
                   status=excluded.status, embedding_model=excluded.embedding_model,
                   source_hash=excluded.source_hash, chunk_count=excluded.chunk_count,
                   index_path=excluded.index_path, error_message=excluded.error_message,
                   built_at=excluded.built_at""",
            (document_id, status, embedding_model, source_hash, len(chunks), index_path, error_message),
        )


def get_document_chunks(document_id: str) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            """SELECT chunk_index, page_number, content, embedding FROM document_chunks
               WHERE document_id = ? ORDER BY chunk_index""",
            (document_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def save_document_pages(document_id: str, pages: list[dict[str, Any]]) -> None:
    with _connection() as connection:
        connection.execute("DELETE FROM document_pages WHERE document_id=?", (document_id,))
        connection.executemany(
            "INSERT INTO document_pages(document_id,page_number,extracted_text,ocr_status) VALUES(?,?,?,?)",
            [(document_id,int(page["page_number"]),str(page.get("text") or ""),str(page.get("ocr_status") or "not_needed")) for page in pages],
        )


def get_document_page_texts(document_id: str) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows=connection.execute("SELECT page_number,extracted_text AS text,ocr_status FROM document_pages WHERE document_id=? ORDER BY page_number",(document_id,)).fetchall()
    return [dict(row) for row in rows]


def update_document_extraction(document_id: str, pages: list[dict[str, Any]], status: str, status_message: str | None, ocr_status: str) -> None:
    full_text="\n\n".join(str(page.get("text") or "") for page in pages)
    with _connection() as connection:
        connection.execute(
            "UPDATE documents SET extracted_text=?,text_length=?,status=?,status_message=?,ocr_status=?,updated_at=datetime('now') WHERE id=?",
            (full_text,len(full_text),status,status_message,ocr_status,document_id),
        )
        connection.execute("DELETE FROM document_pages WHERE document_id=?",(document_id,))
        connection.executemany(
            "INSERT INTO document_pages(document_id,page_number,extracted_text,ocr_status) VALUES(?,?,?,?)",
            [(document_id,int(page["page_number"]),str(page.get("text") or ""),str(page.get("ocr_status") or "not_needed")) for page in pages],
        )


def update_document_message(document_id: str, message: str) -> None:
    with _connection() as connection:
        connection.execute("UPDATE documents SET status_message=?,updated_at=datetime('now') WHERE id=?",(message[:1000],document_id))


def create_user(user: dict[str, Any], claim_legacy_documents: bool = False) -> None:
    with _connection() as connection:
        connection.execute(
            """INSERT INTO users(id,email,full_name,job_title,organization,password_hash,preferences_json,created_at,updated_at)
               VALUES (:id,:email,:full_name,:job_title,:organization,:password_hash,:preferences_json,:created_at,:updated_at)""",
            user,
        )
        if claim_legacy_documents:
            connection.execute("UPDATE documents SET user_id = ? WHERE user_id IS NULL", (user["id"],))


def user_count() -> int:
    with _connection() as connection:
        return int(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0])


def get_user_by_email(email: str) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute("SELECT * FROM users WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
    return dict(row) if row else None


def get_user(user_id: str) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT id,email,full_name,job_title,organization,preferences_json,created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if not row:
        return None
    result = dict(row)
    result["preferences"] = json.loads(result.pop("preferences_json") or "{}")
    return result


def update_user(user_id: str, full_name: str, job_title: str, email: str | None = None) -> None:
    with _connection() as connection:
        if email:
            connection.execute(
                "UPDATE users SET full_name=?, job_title=?, email=?, updated_at=datetime('now') WHERE id=?",
                (full_name, job_title, email, user_id),
            )
        else:
            connection.execute(
                "UPDATE users SET full_name=?, job_title=?, updated_at=datetime('now') WHERE id=?",
                (full_name, job_title, user_id),
            )


def update_password(user_id: str, password_hash: str) -> None:
    with _connection() as connection:
        connection.execute("UPDATE users SET password_hash=?, updated_at=datetime('now') WHERE id=?", (password_hash, user_id))


def update_preferences(user_id: str, preferences: dict[str, Any]) -> None:
    with _connection() as connection:
        connection.execute(
            "UPDATE users SET preferences_json=?, updated_at=datetime('now') WHERE id=?",
            (json.dumps(preferences), user_id),
        )


def create_session(token_hash: str, user_id: str, created_at: str, expires_at: str) -> None:
    with _connection() as connection:
        connection.execute(
            "INSERT INTO sessions(token_hash,user_id,created_at,expires_at) VALUES (?,?,?,?)",
            (token_hash, user_id, created_at, expires_at),
        )


def get_session_user(token_hash: str, now: str) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            """SELECT u.id,u.email,u.full_name,u.job_title,u.organization,u.preferences_json
               FROM sessions s JOIN users u ON u.id=s.user_id
               WHERE s.token_hash=? AND s.expires_at>?""",
            (token_hash, now),
        ).fetchone()
        connection.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
    if not row:
        return None
    user = dict(row)
    user["preferences"] = json.loads(user.pop("preferences_json") or "{}")
    return user


def delete_session(token_hash: str) -> None:
    with _connection() as connection:
        connection.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash,))


def password_hash_for_user(user_id: str) -> str | None:
    with _connection() as connection:
        row = connection.execute("SELECT password_hash FROM users WHERE id=?", (user_id,)).fetchone()
    return str(row[0]) if row else None


def document_stats(user_id: str) -> dict[str, Any]:
    with _connection() as connection:
        row = connection.execute(
            """SELECT COUNT(*) total_documents,
                      SUM(CASE WHEN i.status='ready' THEN 1 ELSE 0 END) processed_documents,
                      SUM(CASE WHEN d.status='failed' OR i.status='failed' THEN 1 ELSE 0 END) failed_documents,
                      SUM(CASE WHEN d.status='processing' OR i.status='processing' THEN 1 ELSE 0 END) processing_documents,
                      SUM(CASE WHEN d.status='needs_ocr' OR d.ocr_status IN ('unavailable','failed') THEN 1 ELSE 0 END) needs_ocr_documents,
                      COALESCE(SUM(d.page_count),0) total_pages
               FROM documents d LEFT JOIN document_indexes i ON i.document_id=d.id
               WHERE d.user_id=?""", (user_id,),
        ).fetchone()
        conversations = connection.execute("SELECT COUNT(*) FROM conversations WHERE user_id=?", (user_id,)).fetchone()[0]
        questions = connection.execute(
            """SELECT COUNT(*) FROM conversation_messages m JOIN conversations c ON c.id=m.conversation_id
               WHERE c.user_id=? AND m.role='assistant'""", (user_id,),
        ).fetchone()[0]
    result = dict(row)
    return {key: int(value or 0) for key, value in {**result, "total_conversations": conversations, "total_questions": questions}.items()}


def recent_activities(user_id: str, limit: int = 10) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            """SELECT a.event,a.details,a.created_at,a.document_id,d.filename
               FROM activities a LEFT JOIN documents d ON d.id=a.document_id
               WHERE a.user_id=? ORDER BY a.created_at DESC LIMIT ?""", (user_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def record_activity(user_id: str | None, event: str, details: str = "", document_id: str | None = None) -> None:
    from datetime import datetime, timezone
    with _connection() as connection:
        connection.execute(
            "INSERT INTO activities(user_id,document_id,event,details,created_at) VALUES (?,?,?,?,?)",
            (user_id, document_id, event, details[:500], datetime.now(timezone.utc).isoformat()),
        )


def delete_document_record(document_id: str, user_id: str) -> dict[str, Any] | None:
    from datetime import datetime, timezone
    with _connection() as connection:
        row = connection.execute(
            "SELECT id,filename,stored_filename FROM documents WHERE id=? AND user_id=?",
            (document_id, user_id),
        ).fetchone()
        if not row:
            return None
        conversations=connection.execute("SELECT id,document_ids_json FROM conversations WHERE user_id=?",(user_id,)).fetchall()
        for convo in conversations:
            ids=json.loads(convo["document_ids_json"] or "[]")
            if document_id in ids:
                ids=[identifier for identifier in ids if identifier != document_id]
                connection.execute(
                    "UPDATE conversations SET document_ids_json=?,updated_at=? WHERE id=?",
                    (json.dumps(ids),datetime.now(timezone.utc).isoformat(),convo["id"]),
                )
        connection.execute("DELETE FROM activities WHERE document_id=? AND user_id=?", (document_id,user_id))
        connection.execute("DELETE FROM documents WHERE id=? AND user_id=?", (document_id, user_id))
    return dict(row)


def create_conversation(user_id: str, title: str, document_ids: list[str]) -> dict[str, Any]:
    from datetime import datetime, timezone
    import uuid
    now = datetime.now(timezone.utc).isoformat()
    identifier = str(uuid.uuid4())
    with _connection() as connection:
        connection.execute(
            "INSERT INTO conversations(id,user_id,title,document_ids_json,created_at,updated_at) VALUES(?,?,?,?,?,?)",
            (identifier, user_id, title[:120], json.dumps(document_ids), now, now),
        )
    return {"id": identifier, "title": title[:120], "document_ids": document_ids, "created_at": now, "updated_at": now}


def list_conversations(user_id: str, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT id,title,document_ids_json,created_at,updated_at FROM conversations WHERE user_id=? ORDER BY updated_at DESC LIMIT ? OFFSET ?",
            (user_id, max(1,min(limit,200)), max(0,offset)),
        ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["document_ids"] = json.loads(item.pop("document_ids_json") or "[]")
        result.append(item)
    return result


def get_conversation(conversation_id: str, user_id: str) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute("SELECT * FROM conversations WHERE id=? AND user_id=?", (conversation_id,user_id)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["document_ids"] = json.loads(item.pop("document_ids_json") or "[]")
    return item


def update_conversation(conversation_id: str, user_id: str, *, title: str | None = None, document_ids: list[str] | None = None) -> bool:
    from datetime import datetime, timezone
    with _connection() as connection:
        if title is not None:
            cursor = connection.execute("UPDATE conversations SET title=?,updated_at=? WHERE id=? AND user_id=?", (title[:120],datetime.now(timezone.utc).isoformat(),conversation_id,user_id))
        elif document_ids is not None:
            cursor = connection.execute("UPDATE conversations SET document_ids_json=?,updated_at=? WHERE id=? AND user_id=?", (json.dumps(document_ids),datetime.now(timezone.utc).isoformat(),conversation_id,user_id))
        else:
            return False
    return cursor.rowcount > 0


def add_conversation_message(conversation_id: str, role: str, content: str, citations: list[dict[str, Any]] | None = None) -> None:
    from datetime import datetime, timezone
    import uuid
    now = datetime.now(timezone.utc).isoformat()
    with _connection() as connection:
        connection.execute(
            "INSERT INTO conversation_messages(id,conversation_id,role,content,citations_json,created_at) VALUES(?,?,?,?,?,?)",
            (str(uuid.uuid4()),conversation_id,role,content,json.dumps(citations or []),now),
        )
        connection.execute("UPDATE conversations SET updated_at=? WHERE id=?",(now,conversation_id))


def get_conversation_messages(conversation_id: str, limit: int = 200) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT id,role,content,citations_json,created_at FROM conversation_messages WHERE conversation_id=? ORDER BY created_at ASC LIMIT ?",
            (conversation_id, max(1,min(limit,500))),
        ).fetchall()
    result=[]
    for row in rows:
        item=dict(row)
        item["citations"]=json.loads(item.pop("citations_json") or "[]")
        result.append(item)
    return result


def conversation_history(conversation_id: str, limit: int = 8) -> list[dict[str, str]]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT role,content FROM conversation_messages WHERE conversation_id=? ORDER BY created_at DESC LIMIT ?",
            (conversation_id,limit),
        ).fetchall()
    return [dict(row) for row in reversed(rows)]


def clear_conversation(conversation_id: str, user_id: str) -> bool:
    with _connection() as connection:
        exists=connection.execute("SELECT 1 FROM conversations WHERE id=? AND user_id=?",(conversation_id,user_id)).fetchone()
        if not exists:return False
        connection.execute("DELETE FROM conversation_messages WHERE conversation_id=?",(conversation_id,))
    return True


def delete_conversation(conversation_id: str, user_id: str) -> bool:
    with _connection() as connection:
        cursor=connection.execute("DELETE FROM conversations WHERE id=? AND user_id=?",(conversation_id,user_id))
    return cursor.rowcount > 0


def related_conversations(document_id: str, user_id: str) -> list[dict[str, Any]]:
    conversations = list_conversations(user_id, limit=200)
    matching = [item for item in conversations if document_id in item["document_ids"]]
    result=[]
    with _connection() as connection:
        for item in matching:
            item = dict(item)
            item["message_count"] = int(connection.execute(
                "SELECT COUNT(*) FROM conversation_messages WHERE conversation_id=?",(item["id"],)
            ).fetchone()[0])
            result.append(item)
    return result


def set_index_status(document_id: str, status: str, error_message: str | None = None) -> None:
    with _connection() as connection:
        connection.execute(
            "UPDATE document_indexes SET status=?,error_message=? WHERE document_id=?",
            (status,error_message,document_id),
        )


def record_index_failure(document_id: str, embedding_model: str, source_hash: str, message: str) -> None:
    with _connection() as connection:
        existing=connection.execute("SELECT 1 FROM document_indexes WHERE document_id=?",(document_id,)).fetchone()
        if existing:
            connection.execute(
                "UPDATE document_indexes SET status='failed',embedding_model=?,source_hash=?,error_message=? WHERE document_id=?",
                (embedding_model,source_hash,message[:1000],document_id),
            )
        else:
            connection.execute(
                "INSERT INTO document_indexes(document_id,status,embedding_model,source_hash,chunk_count,error_message,built_at) VALUES(?,'failed',?,?,0,?,datetime('now'))",
                (document_id,embedding_model,source_hash,message[:1000]),
            )


def get_insight(document_id: str, insight_type: str) -> dict[str, Any] | None:
    with _connection() as connection:
        row=connection.execute("SELECT content_json,updated_at FROM document_insights WHERE document_id=? AND insight_type=?",(document_id,insight_type)).fetchone()
    return {"content":json.loads(row[0]),"updated_at":row[1]} if row else None


def save_insight(document_id: str, insight_type: str, content: Any) -> None:
    from datetime import datetime, timezone
    with _connection() as connection:
        connection.execute(
            "INSERT INTO document_insights(document_id,insight_type,content_json,updated_at) VALUES(?,?,?,?) ON CONFLICT(document_id,insight_type) DO UPDATE SET content_json=excluded.content_json,updated_at=excluded.updated_at",
            (document_id,insight_type,json.dumps(content,ensure_ascii=False),datetime.now(timezone.utc).isoformat()),
        )

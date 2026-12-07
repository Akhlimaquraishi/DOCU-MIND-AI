# Data storage and privacy

SQLite lives at `backend/data/documind.db` by default; PDF originals live in `backend/uploads/`. `DOCUMIND_DATABASE_PATH`, `DOCUMIND_DATA_DIR`, and `DOCUMIND_UPLOAD_DIR` can override these paths. Back up the database and upload directory together. Do not place them in public web roots or source control.

Users have PBKDF2-SHA256 password hashes (random per-user salt). The browser receives an opaque, HTTP-only, SameSite=Strict session cookie; only its hash is saved in SQLite. Account-owned documents, conversations, activity, and preferences are filtered by user ID. The first account can claim legacy unowned documents so data from the earlier single-user prototype remains available.

Deleting a document removes its PDF and related chunks, embeddings, page text, and insight records. Conversation transcripts are kept unless a conversation is separately cleared/deleted. Local Ollama prompts contain retrieved page excerpts; no hosted AI API is used.

For internet-facing use, enable secure cookies, use HTTPS, set production mode, disable public registration after bootstrapping the first account, and restrict CORS. Session tokens use operating-system randomness; the app has no static session-signing secret. Implement recovery/MFA, backups, retention policy, and operational monitoring before offering accounts to external users.


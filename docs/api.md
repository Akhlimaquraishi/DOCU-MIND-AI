# API overview

In development, interactive OpenAPI documentation is served at `/docs` and the schema at `/openapi.json`. These documentation routes are disabled in production. All application data routes require the HTTP-only session cookie except `GET /api/health` and the account creation/sign-in routes (registration can be disabled by the operator).

## Accounts and settings

- `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`
- `PUT /api/auth/profile`, `PUT /api/auth/password`, `PUT /api/auth/preferences`
- `GET /api/ollama/status`

## Documents

- `GET /api/documents` accepts `query`, `status`, `sort`, `page`, and `page_size`; the total for the selected query is in `X-Total-Count`.
- `GET /api/documents/count`, `POST /api/documents` (multipart field `file`)
- `GET /api/documents/{id}/preview`, `/details`, `/download`
- `POST /api/documents/{id}/insights` supports short/detailed/section summaries, key points, dates, entities, topics, and structured insights.
- `POST /api/documents/{id}/reindex`, `DELETE /api/documents/{id}`

## Conversations and dashboard

- `GET/POST /api/conversations`, `GET/PATCH/DELETE /api/conversations/{id}`
- `PUT /api/conversations/{id}/documents`, `DELETE /api/conversations/{id}/messages`
- `POST /api/chat/ask` accepts `document_ids`, `question`, and optional `conversation_id`.
- `GET /api/dashboard/stats`

The server validates document ownership on every document/conversation request. Upload is limited to valid PDFs up to 150 MB; encrypted and duplicate files are rejected.

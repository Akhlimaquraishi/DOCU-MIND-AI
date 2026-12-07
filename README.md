# DocuMind AI

DocuMind AI is a local-first application for searching and asking questions about uploaded PDFs. FastAPI serves the existing seven-page HTML/Tailwind interface, stores metadata and chat history in SQLite, extracts PDF text with PyMuPDF, and uses local Ollama models for embeddings and answers.

> **Deployment status:** prepared for review, not deployed or published. The repository does not contain Git metadata yet. The included Docker configuration has not been built because Docker is unavailable in the current environment.

## Features

- PDF upload, validation, duplicate detection, extraction, optional OCR, and indexing.
- Per-user document library with search, processing filters, sorting, pagination, preview, download, delete, and re-index actions.
- Local RAG over one or multiple selected PDFs, with source filename and page citations.
- Persistent chat threads, follow-up context, conversation management, and document insights.
- SQLite-backed account, document, conversation, activity, and vector records.
- Per-user ownership checks, salted PBKDF2 password hashes, HTTP-only sessions, rate limits, and secure production startup checks.

## Screenshots

Screenshots are intentionally omitted so no personal documents or account details are exposed. Add reviewed, redacted product images here before publishing:

<!-- Screenshot placeholder: main dashboard -->
<!-- Screenshot placeholder: document library -->
<!-- Screenshot placeholder: AI document chat -->

## Architecture

```text
Browser (existing HTML + Tailwind + JavaScript)
             │ same-origin HTTP and session cookie
             ▼
FastAPI ───── SQLite (users, PDFs, page text, chats, insights, vectors)
   │
   ├── PyMuPDF + optional Tesseract OCR
   └── Ollama HTTP API
          ├── qwen2.5:3b (answers and insights)
          └── nomic-embed-text (local embeddings)
```

RAG vectors are stored per document in SQLite and compared with NumPy. FAISS is deliberately not used due to the Windows native-wheel compatibility issue observed in this project. See [architecture](docs/architecture.md), [RAG behavior](docs/rag-pipeline.md), and [database/privacy](docs/database.md).

## Technology stack

- Frontend: existing HTML, Tailwind CSS, and JavaScript.
- Backend: Python 3.14, FastAPI, Uvicorn.
- Data: SQLite; NumPy vector similarity.
- PDF: PyMuPDF; optional system Tesseract OCR for image-based pages.
- AI: local Ollama with `qwen2.5:3b` and `nomic-embed-text`.

No paid AI API is required. Direct Uvicorn runs do not load `.env`; set variables in PowerShell or use Compose, which reads a project `.env` for interpolation.

## Local installation — Windows PowerShell

Open PowerShell in the project folder. If `.venv` does not already exist, create it. Activate the virtual environment and install the project requirements:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
```

If Ollama is not already running as a Windows service, start it in a separate PowerShell window:

```powershell
ollama serve
```

Pull the models once, then run FastAPI from the project folder:

```powershell
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`. For local development, registration is enabled and the first account claims any legacy unowned documents in the database. The app defaults to `http://127.0.0.1:11434` for Ollama when running directly on the same machine.

To use Tesseract OCR on Windows, install the Tesseract application separately and ensure `tesseract.exe` is on `PATH`; restart FastAPI afterward. Text-based PDFs do not require Tesseract.

## Environment configuration

`.env.example` contains safe local-development values and production placeholders. The backend does **not** automatically read a `.env` file. For direct PowerShell runs, set values in that terminal before starting Uvicorn, for example:

```powershell
$env:DOCUMIND_ENV = "development"
$env:DOCUMIND_DEBUG = "false"
$env:DOCUMIND_ALLOW_REGISTRATION = "true"
$env:DOCUMIND_COOKIE_SECURE = "false"
$env:DOCUMIND_CORS_ORIGINS = "http://127.0.0.1:8000,http://localhost:8000"
```

See [.env.example](.env.example) for Ollama, model, cookie, session, CORS, and storage variables. Never put real passwords, tokens, or private file paths in a committed example file.

## Docker Compose — local test setup

Docker Desktop must be installed and running. These commands have not been run in this environment:

```powershell
Copy-Item .env.example .env
docker compose config
docker compose up -d --build
docker compose exec ollama ollama pull qwen2.5:3b
docker compose exec ollama ollama pull nomic-embed-text
```

Compose keeps the app published only on host loopback (`127.0.0.1:8001`), uses a private Compose-network Ollama URL (`http://ollama:11434`), and stores SQLite, uploads, and model weights in named persistent volumes. Open `http://127.0.0.1:8001/` after both models are downloaded. The `0.40.21` Ollama image tag is pinned; review and intentionally update it when adopting a newer release.

For an Ollama server running on the Windows host instead of the Compose network, set `OLLAMA_URL=http://host.docker.internal:11434` in `.env`. For a remote Ollama service, set `OLLAMA_URL` to its private HTTPS or VPN-only endpoint. Do not expose Ollama's API to the public internet. A remote URL currently leaves the local Compose Ollama container running unused; remove its service and dependency in a reviewed deployment-specific change if you choose remote-only inference.

## Testing

```powershell
.\.venv\Scripts\Activate.ps1
python -m unittest discover -s tests -v
python -m compileall -q backend\app tests
```

Check browser JavaScript syntax if Node.js is installed:

```powershell
Get-ChildItem frontend -Filter '*.js' | ForEach-Object { node --check $_.FullName }
```

See [testing guide](docs/testing.md) for isolation guarantees and the manual local Ollama flow.

## Production deployment

Production startup **fails closed** unless debug is off, cookies are secure, registration is disabled, CORS contains only exact HTTPS origins, and explicit persistent database/upload paths are set. Serve the app behind an HTTPS reverse proxy, keep Ollama private, mount persistent storage, and run one Uvicorn worker while using SQLite. Do not use `--reload` in production.

The first account has no separate admin role. For a new production install, keep the app bound to loopback and unreachable through the public proxy; temporarily start in development/setup mode to create the first account, then stop it and restart with `DOCUMIND_ENV=production`, `DOCUMIND_DEBUG=false`, `DOCUMIND_ALLOW_REGISTRATION=false`, `DOCUMIND_COOKIE_SECURE=true`, exact HTTPS CORS origins, and persistent paths. Only then enable the HTTPS proxy. Legacy unowned documents are assigned to the first account, so review the database before first registration if it contains private records.

The production Linux command and full reverse-proxy checklist are in [deployment guide](docs/deployment.md). API health is available at `/api/health`; interactive `/docs` and OpenAPI routes are disabled in production mode and remain available in development.

## GitHub safety

`.gitignore` and `.dockerignore` exclude virtual environments, caches, environment files, SQLite files, PDFs, uploaded data, logs, keys, and temporary build output. The existing `backend/data/documind.db` and the private `backend/uploads` CV remain local and are excluded from Git and Docker build context. They have not been deleted or copied into examples. No `.git` directory exists, so no tracked-file audit or commit has been performed. Initialize Git and review `git status --ignored` before creating a remote or pushing.

## Known limitations and deployment blockers

- Docker is not callable in the current environment, so Compose validation and image build are unverified.
- No Git repository metadata exists yet; GitHub publication still requires local initialization and a final staged-file review.
- Windows Tesseract is not installed. The Docker image includes Tesseract, but its build has not been run.
- Account recovery, MFA, external identity providers, and an admin-role system are not implemented.
- SQLite is appropriate for one machine and one application worker, not multi-node or horizontally scaled writes.
- Model performance depends on CPU/GPU, available memory, model quantization, and context length. Verify resources on the target host before deployment.
- The HTML pages load Tailwind CSS from a CDN; production availability depends on access to that external CDN.
- Backups, HTTPS reverse proxy, monitoring, retention policy, and production secrets/host settings must be configured by the operator.

## Documentation

- [API reference](docs/api.md)
- [Architecture](docs/architecture.md)
- [Database and privacy](docs/database.md)
- [RAG pipeline](docs/rag-pipeline.md)
- [Windows setup](docs/windows-setup.md)
- [Testing](docs/testing.md)
- [Deployment](docs/deployment.md)
- [Troubleshooting](docs/troubleshooting.md)

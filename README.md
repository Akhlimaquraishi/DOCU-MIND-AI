# DocuMind AI — Intelligent Document Assistant

<p align="center">
  <strong>Understand your documents. Ask questions. Find answers with page-level references.</strong>
</p>

<p align="center">
  A local-first AI document intelligence platform powered by Python, FastAPI, Retrieval-Augmented Generation (RAG), and Ollama.
</p>

---

## Overview

**DocuMind AI** is an AI-powered document intelligence application that allows users to upload PDF documents, organize their document library, and ask natural-language questions about their files.

The application combines PDF text extraction, local embeddings, similarity-based retrieval, and locally hosted language models to generate context-aware answers with document and page references.

It is designed to keep document processing and AI inference within a locally controlled environment rather than requiring a paid external AI API.

## Key Features

- **PDF Processing:** Upload, validate, extract, and index PDF documents.
- **Document Management:** Search, filter, sort, preview, download, delete, and re-index documents.
- **AI Document Chat:** Ask questions about one or multiple selected PDFs.
- **Retrieval-Augmented Generation:** Retrieve relevant document chunks before generating answers.
- **Page-Level Citations:** Display source filenames and page references with answers.
- **Conversation History:** Save chat threads and continue previous conversations.
- **Document Insights:** Generate AI-powered document insights.
- **User Authentication:** Session-based accounts and per-user document ownership.
- **Local AI Models:** Use Ollama for embeddings and language-model inference.
- **Docker Support:** Run the application and supporting services through Docker Compose.

## Application Screenshots

Screenshots of the actual application will be added here after reviewing and redacting any personal information.

| Dashboard | Document Library |
|---|---|
| Screenshot coming soon | Screenshot coming soon |

| PDF Upload | AI Document Chat |
|---|---|
| Screenshot coming soon | Screenshot coming soon |

## System Architecture

```text
                  USER
                    |
                    v
             FRONTEND APPLICATION
          HTML + Tailwind CSS + JS
                    |
                    v
               FASTAPI
               BACKEND
                    |
          +---------+---------+
          |         |         |
          v         v         v
      AUTHENTICATION PDF      SQLITE
                   PROCESSING DATABASE
                     |
                     v
                DOCUMENT TEXT
                     |
                     v
                 RAG PIPELINE
                     |
              +------+------+
              |             |
              v             v
          EMBEDDINGS    SIMILARITY
           (OLLAMA)      SEARCH
              |             |
              +------+------+
                     |
                     v
               LOCAL LLM
               Qwen 2.5
                     |
                     v
             ANSWER + SOURCES
```

RAG embeddings are stored in SQLite and compared using NumPy cosine similarity. FAISS is not currently used.

For more details, see the [Architecture Guide](docs/architecture.md) and [RAG Pipeline](docs/rag-pipeline.md).

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | HTML, Tailwind CSS, JavaScript |
| Backend | Python 3.14, FastAPI, Uvicorn |
| Database | SQLite |
| PDF Processing | PyMuPDF |
| OCR | Optional Tesseract |
| Language Model | Ollama, Qwen 2.5 3B |
| Embeddings | nomic-embed-text |
| Vector Similarity | NumPy, Cosine Similarity |
| Containerization | Docker, Docker Compose |

## Project Structure

```text
DOCU-MIND-AI/
|
+-- backend/
|   +-- app/
|   |   +-- main.py
|   |   +-- auth_service.py
|   |   +-- pdf_service.py
|   |   +-- rag_service.py
|   |   +-- ...
|   +-- requirements.txt
|
+-- frontend/
|   +-- main_dashboard/
|   +-- document_library/
|   +-- pdf_upload/
|   +-- ai_document_chat/
|   +-- document_details/
|   +-- login_and_sign_up/
|   +-- settings_and_user_profile/
|
+-- docs/
+-- tests/
+-- Dockerfile
+-- docker-compose.yml
+-- .env.example
+-- .gitignore
+-- .dockerignore
+-- README.md
```

## Installation — Windows

### Prerequisites

- Windows 10 or 11
- Python 3.14
- Git
- Ollama
- Required Ollama models

### 1. Clone the repository

```powershell
git clone https://github.com/Akhlimaquraishi/DOCU-MIND-AI.git
cd DOCU-MIND-AI
```

### 2. Create a virtual environment

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install -r backend\requirements.txt
```

### 4. Download the AI models

Make sure Ollama is installed and running.

```powershell
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
```

If Ollama is not already running as a Windows service, start it in a separate terminal:

```powershell
ollama serve
```

### 5. Start the backend

From the project root:

```powershell
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Open the application:

http://127.0.0.1:8000/

The default local Ollama endpoint is:

http://127.0.0.1:11434

**Note:** The backend does not automatically load `.env` during a direct Uvicorn run. Configure the required environment variables in PowerShell or use Docker Compose.

## Docker Compose

Docker Desktop must be installed and running.

Create a local environment file:

```powershell
Copy-Item .env.example .env
```

Validate the Compose configuration:

```powershell
docker compose config --quiet
```

Build and start the services:

```powershell
docker compose up -d --build
```

Download the models:

```powershell
docker compose exec ollama ollama pull qwen2.5:3b
docker compose exec ollama ollama pull nomic-embed-text
```

Check running services:

```powershell
docker compose ps
```

Open:

http://127.0.0.1:8001/

The Compose configuration publishes the application on host loopback and keeps Ollama on the internal Compose network by default.

Do not expose the Ollama API directly to the public internet.

## Environment Configuration

The `.env.example` file documents the application's configuration variables.

Important configuration areas include:

- Application environment
- Debug mode
- Registration settings
- Session and cookie security
- CORS origins
- Database and upload paths
- Ollama URL
- Model names

Never commit actual credentials, private documents, session secrets, or production environment files.

## Testing

Run automated tests:

```powershell
python -m unittest discover -s tests -v
```

Check Python syntax:

```powershell
python -m compileall -q backend\app tests
```

Check frontend JavaScript syntax if Node.js is installed:

```powershell
Get-ChildItem frontend -Filter '*.js' -Recurse | ForEach-Object {
    node --check $_.FullName
}
```

For manual integration testing, follow the [Testing Guide](docs/testing.md).

## API and Documentation

- [API Reference](docs/api.md)
- [Architecture](docs/architecture.md)
- [Database and Privacy](docs/database.md)
- [RAG Pipeline](docs/rag-pipeline.md)
- [Windows Setup](docs/windows-setup.md)
- [Testing Guide](docs/testing.md)
- [Deployment Guide](docs/deployment.md)
- [Troubleshooting](docs/troubleshooting.md)

The application exposes a health endpoint at:

`/api/health`

Interactive API documentation is available in development mode at:

`/docs`

## Security and Privacy

The project includes:

- Password hashing using PBKDF2-HMAC-SHA256.
- HTTP-only session cookies.
- Per-user document ownership checks.
- Upload validation and duplicate detection.
- Configurable rate limits.
- Production startup configuration checks.

For production, configure HTTPS, secure cookies, exact allowed CORS origins, persistent storage, database backups, and appropriate monitoring.

## Current Status and Limitations

DocuMind AI is a developed project with local development and Docker-based workflows. A publicly hosted production instance is not currently provided.

Known limitations and areas for further improvement:

- SQLite is currently intended for a single application instance rather than horizontally scaled deployments.
- Production-grade distributed rate limiting is not implemented.
- Account recovery, MFA, and external identity providers are not implemented.
- Large-document processing needs additional performance and resource-limit validation.
- OCR requires the Tesseract system dependency.
- Model performance depends on available system memory and CPU/GPU resources.
- Production backups, monitoring, HTTPS reverse proxy, and operational procedures must be configured before public deployment.
- The frontend currently loads Tailwind CSS through a CDN.

AI-generated answers should always be checked against their cited source pages.

## Future Improvements

- More comprehensive RAG evaluation.
- Improved OCR and scanned-document support.
- Advanced document analytics.
- Better large-document processing.
- Production-grade monitoring and backup automation.
- Enhanced accessibility and responsive design.
- Secure public deployment.

## Author

**Akhlima Quraishi**

GitHub: [@Akhlimaquraishi](https://github.com/Akhlimaquraishi)

Project Repository: [DOCU-MIND-AI](https://github.com/Akhlimaquraishi/DOCU-MIND-AI)

---

<p align="center">
  Built with Python, FastAPI, RAG, and Ollama.
</p>

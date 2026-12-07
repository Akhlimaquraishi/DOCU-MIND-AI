# Windows setup

1. Install Python 3.14 and Ollama. Install Tesseract separately only when scanned-PDF OCR is needed.
2. Open PowerShell in the repository root and run the README commands to create `.venv` and install `backend/requirements.txt`.
3. Start Ollama (`ollama serve`) and pull both required models.
4. Start Uvicorn with `python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000`.
5. Visit `http://127.0.0.1:8000/login_and_sign_up/code.html`, register, then upload a PDF.
6. Check `http://127.0.0.1:8000/api/health`, `/api/ollama/status` (after sign-in), and `/docs`.

The default browser cookie is configured for local HTTP. Set `DOCUMIND_COOKIE_SECURE=true` behind HTTPS. To test production-mode checks locally, provide secure cookies, persistent paths, an exact HTTPS CORS origin, and `DOCUMIND_ALLOW_REGISTRATION=false`. Keep data directories backed up and private.


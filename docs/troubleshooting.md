# Troubleshooting

- **Ollama unavailable:** start `ollama serve`; check `http://127.0.0.1:11434/api/tags`.
- **Model missing:** run `ollama pull qwen2.5:3b` and `ollama pull nomic-embed-text`.
- **Embedding/index error:** verify Ollama and the embedding model, then use Re-index from the library/details page.
- **Scanned PDF has no text:** install Tesseract and ensure `tesseract.exe` is on PATH; re-index the document.
- **401 or login loop:** sign in again; browser cookies must be enabled. Use the same host (`localhost` or `127.0.0.1`) consistently.
- **403 when registering:** the server operator has disabled account creation. Ask the operator to enable registration only in a protected setup window.
- **Production server refuses to start:** check that debug is off, registration is disabled, cookies are secure, CORS contains exact HTTPS origins, and database/upload paths are persistent and explicitly set.
- **Port 8000 is busy:** choose another port and open that same origin in the browser.
- **Upload rejected:** only valid, unencrypted PDFs up to 150 MB are accepted; duplicate content is rejected.
- **Native FAISS import error:** the current design uses SQLite and NumPy vectors and does not require FAISS.


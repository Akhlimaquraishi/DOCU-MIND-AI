# Architecture

The browser loads the existing HTML pages from FastAPI. Page JavaScript calls same-origin `/api/...` routes with the HTTP-only session cookie. FastAPI authenticates each request, scopes records to the account, and uses SQLite for metadata, extracted page text, messages, insights, and chunk vectors.

On upload, the backend validates and stores the PDF, extracts page text, optionally OCRs image pages if Tesseract exists, splits text by page into overlapping chunks, and asks Ollama for local embeddings. Retrieval compares normalized vectors in NumPy and returns only the best matching chunks from the selected document set. Qwen receives that evidence and conversation context; citations are checked against those retrieved chunks before being returned.

Ollama is a separate local service. It must be running and have both `qwen2.5:3b` and `nomic-embed-text` pulled. SQLite vector storage avoids native FAISS dependency issues on the current Windows/Python installation.


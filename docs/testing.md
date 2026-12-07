# Testing

Run the dependency-light unit checks from the repository root:

```powershell
python -m unittest discover -s tests -v
python -m compileall backend\app
```

The unit tests use a temporary SQLite database and do not touch `backend/data/documind.db` or the user's uploaded PDFs. For manual integration, start Ollama and FastAPI, register/sign in, upload a PDF, wait for indexing, then ask one answerable and one unanswerable question and inspect the cited page. Test one scanned PDF separately if Tesseract is installed.


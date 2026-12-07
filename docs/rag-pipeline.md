# Retrieval and answer behavior

Page text is split into about 1,200-character chunks with overlap and page labels. Each chunk is embedded using the local Ollama `nomic-embed-text` model and saved as a normalized float vector in SQLite. Index state stores its source hash and model name, so an unchanged indexed PDF does not need chunk embeddings recreated for each question. Each question gets one query embedding and NumPy cosine ranking. The selected documents are capped at ten and indexed independently.

Only retrieved source chunks are sent as factual evidence to `qwen2.5:3b`. Conversation history may clarify follow-up wording, but prompts instruct the model not to use it as evidence. The server validates every citation against the retrieved document/page pairs. With no evidence, the API returns a clear insufficient-information response.

Limitations: retrieval thresholds and chunk size are simple defaults, and model output is not a guarantee of correctness. Review cited source pages for important decisions. Tables, scanned handwriting, and complex layouts may extract poorly; OCR depends on Tesseract.


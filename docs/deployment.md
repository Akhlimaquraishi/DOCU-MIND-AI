# Production deployment preparation

This project is prepared for deployment but has **not** been deployed. Production mode validates its safety settings at startup and refuses to start with debug enabled, insecure cookies, public registration enabled, non-HTTPS/wildcard/local CORS origins, or implicit database/upload paths.

## Production environment

Set these values in the deployment environment (or Compose `.env` file, which must stay private):

```dotenv
DOCUMIND_ENV=production
DOCUMIND_DEBUG=false
DOCUMIND_ALLOW_REGISTRATION=false
DOCUMIND_COOKIE_SECURE=true
DOCUMIND_SESSION_DAYS=14
DOCUMIND_CORS_ORIGINS=https://documind.example.org
DOCUMIND_DATABASE_PATH=/data/documind.db
DOCUMIND_UPLOAD_DIR=/uploads
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_EMBED_MODEL=nomic-embed-text
OLLAMA_URL=http://ollama:11434
```

Replace the example host with the exact HTTPS origin serving the frontend. Production startup also requires the database and upload variables to be explicitly set. The Compose file mounts those paths to persistent named volumes. For a direct Linux service, choose durable paths owned by the service user and include both paths in backups.

No application signing secret is required: session tokens are generated from OS randomness, and only token hashes are stored in SQLite. Do not add a plaintext password or model access token to source control. If Ollama is behind an authenticated gateway, supply credentials through the secret facility of the deployment platform rather than hardcoding them in Compose.

## First account bootstrap

There is no administrator role. The first registered account owns legacy unassigned documents. Do not expose the app publicly while creating this account.

1. Bind the service to loopback only and start in `development` mode with registration enabled. For Compose, keep its `127.0.0.1:8000:8000` binding and do not route the public reverse proxy to it yet.
2. Create the first account from the server itself or through a trusted SSH tunnel. If legacy records exist, confirm that they should belong to this account; the first account claims them.
3. Stop the app, set the production values above, and restart. Production mode disables registration by default and startup rejects `DOCUMIND_ALLOW_REGISTRATION=true`.
4. Verify the site through HTTPS and confirm that a new registration is rejected before enabling ordinary traffic.

For an existing database with registered users, keep registration disabled. Never expose the temporary bootstrap configuration to the internet.

## Reverse proxy and process

Terminate TLS at a maintained reverse proxy such as Nginx or Caddy. Forward only to the private Uvicorn listener, preserve the external HTTPS scheme, set request body limits at the proxy, and do not publish the app or Ollama ports to the public interface. Use the same exact public hostname in `DOCUMIND_CORS_ORIGINS`.

On a single Linux host, create a dedicated unprivileged service account and persistent directories, then start one worker (SQLite is not configured for multi-node or multi-worker write scaling):

```bash
export DOCUMIND_ENV=production
export DOCUMIND_DEBUG=false
export DOCUMIND_ALLOW_REGISTRATION=false
export DOCUMIND_COOKIE_SECURE=true
export DOCUMIND_CORS_ORIGINS=https://documind.example.org
export DOCUMIND_DATABASE_PATH=/var/lib/documind/documind.db
export DOCUMIND_UPLOAD_DIR=/var/lib/documind/uploads
export OLLAMA_URL=http://127.0.0.1:11434
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Manage this command with a service manager (for example, systemd), not an interactive shell. Set environment values in a root-owned service environment file or secret manager. Do not use `--reload` in production. The health endpoint is `GET /api/health`; `/docs`, `/redoc`, and `/openapi.json` are disabled in production mode.

## Ollama: local and remote

- Direct Uvicorn on the Ollama host: `OLLAMA_URL=http://127.0.0.1:11434`.
- Compose services on the same private network: `OLLAMA_URL=http://ollama:11434`.
- Docker Desktop connecting to Ollama on the Windows/Mac host: `OLLAMA_URL=http://host.docker.internal:11434`.
- Separate server: use a private network/VPN endpoint, preferably HTTPS, and firewall it so only the app can reach it. Never expose the Ollama API publicly without a secured gateway.

The provided Compose file starts its own pinned Ollama image. If using a remote Ollama instance, override `OLLAMA_URL`; the bundled local Ollama service will still start unless removed in a reviewed deployment-specific Compose override.

Pull both models on the Ollama host before accepting requests:

```bash
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
ollama show qwen2.5:3b
ollama show nomic-embed-text
```

Budget persistent disk for both downloaded model weights and additional working space. Size RAM/VRAM for the chosen quantization and context length; model files alone do not represent peak inference memory. CPU-only operation works but can be slow. Measure the selected hardware and concurrency before promising response times.

## Docker

The Dockerfile pins the Python patch release, runs as a non-root user, includes Tesseract, and has an HTTP health check. Compose persists SQLite data, PDFs, and Ollama model weights separately and binds the app to host loopback. The `ollama/ollama:0.40.21` image tag is pinned and should be deliberately reviewed during updates.

Docker was unavailable in the audit shell, so neither `docker compose config` nor `docker compose build` could be run. The Dockerfile, Linux permissions, Tesseract installation, health check, and volume ownership must be verified on a Docker-enabled host before deployment.

## Operations and known blockers

- Back up the SQLite file and uploads volume together; test restoration before launch.
- Keep logs private and avoid recording prompts, PDF text, session cookies, or passwords.
- The built-in rate limiter is in-memory and per process. Keep one worker or replace it with a shared limiter before scaling.
- Add account recovery/MFA and an administrator lifecycle before offering public multi-user accounts.
- Review CDN dependencies, model licensing, retention requirements, and the security posture of any remote Ollama gateway.
- The current directory is not a Git repository. Initialize and inspect staged files before connecting a remote; never commit `.env`, the SQLite file, uploads, or private PDFs.
- No deployment, GitHub remote, or publication has been performed.

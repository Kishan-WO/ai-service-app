# Langfuse on my PC (Day 15)

Langfuse is the tool that holds the traces of `/ask`, `/chat` and `/extract` and shows the dashboard. It runs in its own Docker Compose project, next to this one. **This folder holds only my part**; Langfuse's own files are not copied here.

## What is here
| File | What it is |
|---|---|
| `docker-compose.override.yml` | My change of Langfuse's compose file: the **ports on my PC**, all bound to `127.0.0.1` (web 3001, minio 9090/9091, redis 6390, postgres 5442), because 3000, 6379 and 5432 are used by other things of mine. Langfuse's own `docker-compose.yml` is not edited. |

## How I set it up
1. Clone Langfuse **next to** this project (not inside it): `git clone --depth 1 https://github.com/langfuse/langfuse.git` (mine is commit `896d83e`, 1 December 2026; the images are tag `4`, server version 4.91.0).
2. In that folder, make a `.env` from Langfuse's `.env.prod.example` and give each secret a **new random value** (`NEXTAUTH_SECRET`, `SALT`, `ENCRYPTION_KEY`, and the passwords of Postgres, ClickHouse, Redis and MinIO, and the three S3 secret keys). **This file has secrets: it is not in git, and it must never be committed or pasted anywhere.**
3. Copy `docker-compose.override.yml` from here into that folder, next to Langfuse's `docker-compose.yml`.
4. `docker compose up -d` in that folder (the project is called `langfuse`). Check: `http://localhost:3001/api/public/health` gives `{"status":"OK","version":"4.91.0"}`.
5. Open `http://localhost:3001`, make an account, an organisation and a project, and create an **API key pair** (Settings, API Keys).
6. Put the keys in the `.env` of **this** project (never in git): `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL=http://localhost:3001`. Tracing is off when a key is missing.

## Rules
- **Never `docker compose down -v`** in the Langfuse folder: `-v` deletes the volumes, which means all traces and the dashboard.
- The Langfuse clone is **another project's repository** (its remote is Langfuse's). I do not commit or push there. Only the files in this folder belong to my repository.
- The ports are on `127.0.0.1` only, so no other device can reach Langfuse.

Where it is used: `src/ai_service/core/tracing.py` (settings `LANGFUSE_*` in `core/config.py`), and the log of what I built and saw is in `notes/day-15/README.md`.

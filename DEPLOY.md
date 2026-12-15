# Running the server stack (Day 21, task 5)

`docker-compose.prod.yml` is the stack for a server: PostgreSQL, Redis, the API, the worker,
the frontend, and Caddy, which gives HTTPS. Only Caddy opens ports (80 and 443). It stands
alone: `docker-compose.yml` stays the development stack.

## On this PC (done, no VM)
```powershell
docker compose --env-file .env.deploy -f docker-compose.prod.yml up -d --build --wait
```
`.env.deploy` holds only `DOMAIN=localhost` and `POSTGRES_PASSWORD=...` (git ignores it).
The secrets of the app still come from `.env`. Then open `https://localhost`. Caddy makes its
own certificate for `localhost`, so a browser warns once; `curl -k` skips the check.

Stop it with `docker compose --env-file .env.deploy -f docker-compose.prod.yml down`
(without `-v`: that would delete the database).

## On a VM
| Need | Note |
|---|---|
| a Linux VM | 2 CPU, 4 GB RAM, 20 GB disk is a sensible start (not measured) |
| Docker with the compose plugin | |
| a domain name | an A record to the VM; Caddy then gets a real certificate by itself |
| open ports | 22, 80, 443 only |

```bash
git clone https://github.com/Kishan-WO/ai-service-app.git && cd ai-service-app
cp .env.example .env        # edit it on the server (see below)
printf 'DOMAIN=your.domain\nPOSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 16)" > .env.deploy
docker compose --env-file .env.deploy -f docker-compose.prod.yml up -d --build --wait
curl https://your.domain/health
```

In the server's `.env`:

| Name | Value |
|---|---|
| `SECRET_KEY` | new, 32 characters or more, not the one of your PC |
| `LLM_API_KEY`, `LLM_MODEL`, `JINA_API_KEY` | as you use them |
| `TENANT_DAILY_TOKEN_LIMIT`, `TENANT_DAILY_COST_LIMIT_USD` | set them: anyone can register |
| `LLM_FALLBACK_BACKEND` | a second provider, if you have one |

## Not covered
Database backups and a restore test, a firewall beyond the three ports, releases by image tag.

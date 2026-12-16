# Deploying Tracewell

Not deployed yet. These steps put the public-data demo on one small VM. Every public
URL comes from environment variables; nothing in the code names a domain.

## What runs

| Service | Port (host, loopback only) | Notes |
|---|---|---|
| Postgres 16 | none (internal network) | Demo data, recreated by the seed endpoint |
| Redis 7 | none (internal network) | Live progress pub/sub; investigations still finish without it |
| Backend (FastAPI) | 127.0.0.1:8077 | `/api/*`, `/ws/*`, `/health`, `/docs` |
| Frontend (Next.js standalone) | 127.0.0.1:3077 | Calls the API on the same origin |
| Caddy | 80, 443 | TLS and routing, config in `deploy/Caddyfile` |

## Option A: one small VM (recommended)

Any Ubuntu 24.04 VM with 2 vCPU and 2 GB RAM works (Hetzner CX22, a DigitalOcean basic
droplet, an Azure B2s, or an Oracle Cloud free-tier Ampere VM). The Next.js build needs
about 2 GB, so add swap on a 1 to 2 GB machine.

1. **DNS.** Pick the hostname, for example `tracewell.patrickattankurugu.com`, and add an
   A record pointing to the VM's public IP. (Not pointed yet.)
2. **Firewall.** Allow 22, 80 and 443 only.
3. **Install Docker and Caddy.**
   ```bash
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker $USER && newgrp docker
   sudo apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl
   curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
   curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
   sudo apt-get update && sudo apt-get install -y caddy
   ```
4. **Optional swap** (1 to 2 GB machines):
   ```bash
   sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
   ```
5. **Get the code.** The repo is private, so use a read-only deploy key:
   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/tracewell_deploy -N ""
   # add ~/.ssh/tracewell_deploy.pub to GitHub: repo Settings > Deploy keys (read-only)
   GIT_SSH_COMMAND="ssh -i ~/.ssh/tracewell_deploy" git clone git@github.com:PatrickAttankurugu/tracewell-ai.git
   cd tracewell-ai
   ```
6. **Environment.** Create `.env` in the repo root:
   ```bash
   cat > .env <<'EOF'
   POSTGRES_PASSWORD=<long random string>
   SECRET_KEY=<long random string>
   CORS_ORIGINS=https://tracewell.patrickattankurugu.com
   ADMIN_TOKEN=<long random string>
   LLM_PROVIDER=anthropic
   ANTHROPIC_API_KEY=
   ANTHROPIC_MODEL=claude-sonnet-5-5
   LLM_RATE_LIMIT_PER_IP=5
   LLM_RATE_LIMIT_WINDOW_SECONDS=3600
   LLM_DAILY_CAP=200
   EOF
   ```
   Leave `ANTHROPIC_API_KEY` empty to run on the deterministic fallbacks (no cost). Set it
   to turn on Claude; set a spend limit on the Anthropic Console workspace first. The
   rate limit and daily cap apply to the endpoints that can call a model (new alert,
   re-run, SAR draft, Copilot). At the measured eval cost (see the main README) the
   default daily cap of 200 bounds the worst case to roughly 200 investigations a day;
   lower it for a cheaper ceiling. The Copilot runs on the same Claude provider and
   counts against the same limits. No Gemini key is needed: without one, precedent
   matching uses lexical similarity (no embedding model in the image).
   `ADMIN_TOKEN` guards POST `/api/v1/seed`, which wipes and re-creates the demo data;
   leave it empty to disable that endpoint. `docker-compose.prod.yml` sets
   `TRUST_PROXY_HEADERS=true` because the backend is only reachable through Caddy.
7. **Start the stack.**
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   curl -s http://127.0.0.1:8077/health
   ```
8. **Seed the synthetic demo data.**
   ```bash
   curl -s -X POST -H "X-Admin-Token: $(grep ^ADMIN_TOKEN= .env | cut -d= -f2-)" \
     http://127.0.0.1:8077/api/v1/seed
   ```
9. **Caddy.**
   ```bash
   sudo cp deploy/Caddyfile /etc/caddy/Caddyfile
   echo 'TRACEWELL_HOSTNAME=tracewell.patrickattankurugu.com' | sudo tee /etc/default/caddy
   sudo mkdir -p /etc/systemd/system/caddy.service.d
   printf '[Service]\nEnvironmentFile=/etc/default/caddy\n' | sudo tee /etc/systemd/system/caddy.service.d/env.conf
   sudo systemctl daemon-reload && sudo systemctl restart caddy
   ```
10. **Check.** Open `https://<hostname>/evaluation` and `https://<hostname>/health`.

### Updates

Push to GitHub first, then pull on the server:

```bash
cd ~/tracewell-ai && GIT_SSH_COMMAND="ssh -i ~/.ssh/tracewell_deploy" git pull
docker compose -f docker-compose.prod.yml up -d --build
```

### Eval results on the server

The dashboard reads `backend/eval/results/*.json`, which ship in the backend image.
To add a real-model run, run it locally or in CI, commit the result file, and redeploy:

```bash
ANTHROPIC_API_KEY=... python -m backend.eval.run --llm anthropic --out anthropic --max-cost-usd 4
```

## Option B: free hosting, split frontend and backend

- **Frontend on Vercel (free).** Import the repo with root directory `frontend`, and set
  `NEXT_PUBLIC_API_URL=https://<backend-hostname>` at build time.
- **Backend** on any container host with a free or low tier (Render, Fly.io, Railway, or
  Koyeb) using `backend/Dockerfile`, plus a managed Postgres (Neon or Supabase free tier).
  Set `DATABASE_URL` (with the `postgresql+asyncpg://` scheme), `CORS_ORIGINS=https://<frontend-hostname>`
  and optionally `REDIS_URL` (Upstash). Without Redis the live progress stream is silent,
  but investigations still complete and the eval page is unaffected.
- Free tiers sleep when idle, so the first request after a pause is slow.

## Before going public

- Keep the demo unauthenticated only while it holds synthetic data.
- Confirm `.env` is not committed (`.gitignore` covers it).
- Run `python -m pytest -q` and the two offline evals; CI does both on every push.

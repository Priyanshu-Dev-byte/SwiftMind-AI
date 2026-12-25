# Oracle Cloud Always Free (ARM64) Deployment Guide

Deploy **SwiftMind AI** at **\$0/month** on an **Oracle Cloud Infrastructure (OCI) Always Free** Ubuntu ARM64 VM using **prebuilt GHCR images**, **Gemini API (free tier)** for primary answer generation, **local Ollama `nomic-embed-text`** for embeddings, **Qdrant** for persistent vector search, and **Caddy** for automatic HTTPS + Basic Auth + API rate limiting.

> **Cost safety**: Always verify the green **"Always Free Eligible"** badge before clicking *Create*. Do **not** upgrade to Pay-As-You-Go or create paid load balancers / NAT gateways.

---

## 1. Architecture & Multi-Arch Verification

Every image in the stack publishes native **`linux/amd64` AND `linux/arm64`** manifests (verified via `docker manifest inspect`):

| Image | `linux/amd64` | `linux/arm64` | Role |
| :--- | :---: | :---: | :--- |
| `ghcr.io/priyanshu-dev-byte/swiftmind-ai-backend` | Yes | Yes | FastAPI + idempotent ingestion (via CI Buildx) |
| `ghcr.io/priyanshu-dev-byte/swiftmind-ai-frontend` | Yes | Yes | React SPA + Nginx reverse proxy + rate limiting |
| `qdrant/qdrant:v1.13.6` | Yes | Yes | Vector DB (`swiftmind_qdrant_data`) |
| `ollama/ollama:0.6.8` | Yes | Yes | Local `nomic-embed-text` embeddings (optional Qwen) |
| `curlimages/curl:8.12.1` | Yes | Yes | One-shot `ollama-init` model puller |
| Base images (`python:3.12-slim`, `node:22-alpine`, `nginxinc/nginx-unprivileged:1.27-alpine`) | Yes | Yes | Verified multi-arch builds |

---

## 2. Create the Always Free Ubuntu ARM64 VM

1. Sign up / sign in at [cloud.oracle.com](https://cloud.oracle.com/) (select a home region close to your users).
2. Go to **Compute → Instances → Create Instance**.
3. **Name**: `swiftmind-ai`
4. **Image**: *Canonical Ubuntu 24.04 Minimal aarch64* (or 22.04 Minimal aarch64) — confirm **Always Free Eligible**.
5. **Shape**: *Ampere → `VM.Standard.A1.Flex`* (**Always Free Eligible**):
   - Recommended starting size: **2 OCPUs, 12 GB RAM** (Always Free allows up to **4 OCPUs, 24 GB RAM** total across your tenancy).
6. **Boot Volume**: `50 GB` (Always Free includes up to `200 GB` total block storage — plenty for the `5.2 GB` Ollama image, `nomic-embed-text`, and Qdrant vectors).
7. **Networking**: Use default public VCN subnet and **Assign a public IPv4 address**.
8. **SSH Keys**: Download the generated private key (`ssh-key-*.key`) or paste your existing `~/.ssh/id_ed25519.pub`.
9. Click **Create** and note the instance's **Public IP**.

> **Tip**: If OCI says *"Out of host capacity"* for `A1.Flex`, try another Availability Domain (`AD-1`, `AD-2`, `AD-3`) or start with **2 OCPUs / 12 GB RAM** instead of 4 / 24.

---

## 3. Configure Firewall Rules (Least Privilege)

Only open **SSH (`22`), HTTP (`80`), and HTTPS (`443`)**. Never expose `3000`, `6333`, `8000`, or `11434` to the public internet (`docker-compose.ghcr.yml` binds them to `127.0.0.1` only!).

### A. Oracle Cloud VCN Security List
1. Instance details → click your **Subnet** → click **Default Security List**.
2. **Add Ingress Rules**:
   - Source `0.0.0.0/0`, TCP port **`80`** (HTTP — Let's Encrypt ACME challenge + redirect)
   - Source `0.0.0.0/0`, TCP port **`443`** (HTTPS)
   - Keep TCP port **`22`** restricted to `<your-ip>/32` if possible.

### B. Connect via SSH & Open Ubuntu Firewall
```bash
chmod 600 ssh-key-*.key
ssh -i ssh-key-*.key ubuntu@<VM_PUBLIC_IP>

# Oracle Ubuntu images block 80/443 via iptables by default
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo apt-get update && sudo apt-get install -y iptables-persistent
sudo netfilter-persistent save
```

---

## 4. Install Docker Engine & Compose Plugin

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"
newgrp docker

# Verify ARM64 architecture & versions
uname -m                  # should print: aarch64
docker --version
docker compose version
```

---

## 5. Prepare Deployment Files (No Source Code Required)

Create `/opt/swiftmind` and download **only** the 3 deployment files + create `.env`:

```bash
sudo mkdir -p /opt/swiftmind/scripts
sudo chown -R "$USER:$USER" /opt/swiftmind
cd /opt/swiftmind

RAW="https://raw.githubusercontent.com/Priyanshu-Dev-byte/SwiftMind-AI/main"
curl -fsSL "$RAW/docker-compose.yml"        -o docker-compose.yml
curl -fsSL "$RAW/docker-compose.ghcr.yml"   -o docker-compose.ghcr.yml
curl -fsSL "$RAW/scripts/ollama-init.sh"    -o scripts/ollama-init.sh
chmod +x scripts/ollama-init.sh
```

Create `/opt/swiftmind/.env` (restrict permissions to owner only!):

```bash
cat <<'EOF' > /opt/swiftmind/.env
# --- GHCR Image Pin (replace latest with a verified Git SHA for production) ---
GHCR_OWNER=priyanshu-dev-byte
IMAGE_TAG=latest

# --- Primary LLM: Google Gemini (free tier, no billing) ---
LLM_PROVIDER=gemini
GEMINI_API_KEY=PASTE_YOUR_GEMINI_API_KEY_HERE
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_TIMEOUT_SECONDS=60

# --- Embeddings: Local Ollama (always enabled, lightweight ~274 MB) ---
OLLAMA_EMBED_MODEL=nomic-embed-text

# --- Optional Local Qwen LLM (keep false on cloud VM to save RAM & disk) ---
OLLAMA_PULL_LLM=false
OLLAMA_LLM_MODEL=qwen2.5:1.5b

# --- Qdrant & Security ---
QDRANT_COLLECTION=swift_docs
TOP_K=5
INGEST_FORCE=false
CORS_ORIGINS=https://swiftmind.YOUR_DOMAIN.com
LOG_LEVEL=INFO
EOF

chmod 600 /opt/swiftmind/.env
```

> **Resource optimization**: Keeping `OLLAMA_PULL_LLM=false` skips downloading `qwen2.5:1.5b` (`941 MB` disk + `~2.0 GiB` extra RAM). You can enable it later anytime by setting `OLLAMA_PULL_LLM=true` and `LLM_PROVIDER=ollama`.

---

## 6. Pull Prebuilt ARM64 Images & Start SwiftMind AI

If your GHCR packages are **private**, authenticate once with a classic GitHub PAT (`read:packages` scope):

```bash
echo "$GHCR_READ_TOKEN" | docker login ghcr.io -u priyanshu-dev-byte --password-stdin
```

If packages are **public**, no login is required. Pull and start:

```bash
cd /opt/swiftmind

docker compose -f docker-compose.yml -f docker-compose.ghcr.yml pull
docker compose -f docker-compose.yml -f docker-compose.ghcr.yml up -d
```

What happens automatically on first start:
1. `qdrant` and `ollama` start (volumes: `swiftmind_qdrant_data`, `swiftmind_ollama_data`, `swiftmind_docs_cache`).
2. `ollama-init` pulls `nomic-embed-text` (`~274 MB`; skips Qwen since `OLLAMA_PULL_LLM=false`).
3. `ingest` downloads `swiftlang/swift-book` and indexes all **949 chunks** into Qdrant once.
4. `backend` (non-root `UID 10001`) starts healthy on `127.0.0.1:8000`.
5. `frontend` (non-root `UID 101`, with `/api/ask` rate limiting at **`15 req/min` per IP, burst `5`**) starts healthy on `127.0.0.1:3000`.

Watch ingestion progress:
```bash
docker logs -f swiftmind-ingest
```

---

## 7. Enable HTTPS + Basic Auth with Caddy (Free Let's Encrypt)

Point a domain or free subdomain (e.g., DuckDNS) `A` record to `<VM_PUBLIC_IP>`, then install Caddy:

```bash
sudo apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt-get update && sudo apt-get install -y caddy

# Generate a bcrypt password hash for Basic Auth
caddy hash-password --plaintext 'CHANGE_TO_STRONG_PASSWORD'
```

Edit `/etc/caddy/Caddyfile` (ready-to-copy template: [deploy/Caddyfile.example](../deploy/Caddyfile.example)):

```caddyfile
swiftmind.YOUR_DOMAIN.com {
    encode gzip zstd

    # Protect the entire app & free-tier Gemini quota with Basic Auth
    basic_auth /* {
        demo <PASTE_BCRYPT_HASH_HERE>
    }

    # Security headers
    header {
        Strict-Transport-Security "max-age=31536000; includeSubDomains"
        X-Content-Type-Options "nosniff"
        X-Frame-Options "SAMEORIGIN"
        Referrer-Policy "strict-origin-when-cross-origin"
    }

    reverse_proxy 127.0.0.1:3000
}
```

Reload Caddy:
```bash
sudo systemctl enable --now caddy
sudo systemctl reload caddy
```

*(No domain? Use a free **Cloudflare Tunnel** (`cloudflared`) pointing to `http://127.0.0.1:3000` with Zero Trust Access login — zero open inbound ports required!)*

### Optional: Built-in Nginx Rate Limiting Details
[frontend/nginx.conf](../frontend/nginx.conf) enforces:
- `limit_req_zone $binary_remote_addr zone=ask_limit:10m rate=15r/m;`
- `burst=5 nodelay` on `POST /api/ask` returning **`HTTP 429 Too Many Requests`** when exceeded
- `client_max_body_size 1m;`
- `/healthz` exempt from Basic Auth and rate limits

---

## 8. Deployment Verification Commands

```bash
cd /opt/swiftmind

# 1. Check all container statuses & health
docker compose -f docker-compose.yml -f docker-compose.ghcr.yml ps -a

# 2. Check local liveness & readiness
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/ready | python3 -m json.tool

# 3. Verify live Gemini RAG answer + citations
curl -s -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"How do Swift actors prevent data races?","top_k":5}' | python3 -m json.tool

# 4. Verify Nginx rate limiting (expect 429 after burst)
for i in $(seq 1 10); do
  curl -s -o /dev/null -w "req $i -> %{http_code}\n" \
    -X POST http://127.0.0.1:3000/api/ask \
    -H "Content-Type: application/json" \
    -d '{"question":"Test","provider":"mock"}'
done

# 5. Verify HTTPS + Basic Auth externally (expect 401 without creds, 200 with creds)
curl -I https://swiftmind.YOUR_DOMAIN.com
curl -u demo:YOUR_PASSWORD -I https://swiftmind.YOUR_DOMAIN.com

# 6. Check memory, CPU & persistent volumes
docker stats --no-stream
docker volume ls
```

---

## 9. Upgrade & Rollback Commands

All vectors (`swiftmind_qdrant_data`) and models (`swiftmind_ollama_data`) persist across every upgrade and rollback.

### Upgrade to a new Git SHA build
```bash
cd /opt/swiftmind
# Edit IMAGE_TAG in .env to the new commit SHA (e.g. a1b2c3d)
sed -i 's/^IMAGE_TAG=.*/IMAGE_TAG=<NEW_SHA>/' .env

docker compose -f docker-compose.yml -f docker-compose.ghcr.yml pull backend frontend ingest
docker compose -f docker-compose.yml -f docker-compose.ghcr.yml up -d
```

### Rollback instantly to a previous SHA
```bash
cd /opt/swiftmind
sed -i 's/^IMAGE_TAG=.*/IMAGE_TAG=<PREVIOUS_GOOD_SHA>/' .env

docker compose -f docker-compose.yml -f docker-compose.ghcr.yml up -d
curl -s http://127.0.0.1:8000/ready
```

### Check & back up Qdrant vectors
```bash
curl -s -X POST http://127.0.0.1:6333/collections/swift_docs/snapshots | python3 -m json.tool
```

### Safe shutdown (preserves all volumes)
```bash
docker compose -f docker-compose.yml -f docker-compose.ghcr.yml stop
```
*(Never run `docker compose down -v` unless you intentionally want to wipe models and re-ingest all 949 chunks.)*

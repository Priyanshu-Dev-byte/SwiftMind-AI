# GHCR Publishing & Second-Machine Deployment

This guide explains how to publish **SwiftMind AI** images to **GitHub Container Registry (`ghcr.io`)** tagged with immutable **Git commit SHAs**, and deploy on a second machine **without source code builds**.

> **Important**: Nothing is pushed automatically. Verify the secret scan (`docker history`) and explicitly approve before pushing.

---

## 1. Initialize Git (if not yet initialized) & Compute Commit SHA

```bash
git init
git add .
git status   # Confirm .env is NOT listed (ignored via .gitignore)
git commit -m "feat: SwiftMind AI production RAG stack with verified benchmarks"

export GHCR_OWNER="<your-github-username-lowercase>"
export GIT_SHA="$(git rev-parse --short HEAD)"
export VERSION="1.0.0"
```

PowerShell:
```powershell
$env:GHCR_OWNER = "<your-github-username-lowercase>"
$env:GIT_SHA    = (git rev-parse --short HEAD).Trim()
$env:VERSION    = "1.0.0"
```

---

## 2. Authenticate to GHCR (Classic PAT with `write:packages`)

Never pass tokens directly as CLI arguments or commit them:

```bash
echo "$GHCR_TOKEN" | docker login ghcr.io -u "$GHCR_OWNER" --password-stdin
```

```powershell
$env:GHCR_TOKEN | docker login ghcr.io -u $env:GHCR_OWNER --password-stdin
```

---

## 3. Build, Tag with Git SHA + Version, Scan & Push

Only publish optimized multi-stage images (never `Dockerfile.naive`):

```bash
# Backend (380 MB disk / 87.3 MB compressed, non-root UID 10001)
docker build -f backend/Dockerfile \
  -t ghcr.io/${GHCR_OWNER}/swiftmind-ai-backend:${GIT_SHA} \
  -t ghcr.io/${GHCR_OWNER}/swiftmind-ai-backend:${VERSION} \
  -t ghcr.io/${GHCR_OWNER}/swiftmind-ai-backend:latest \
  backend

# Frontend (74.5 MB disk / 21.2 MB compressed, non-root UID 101)
docker build -f frontend/Dockerfile \
  -t ghcr.io/${GHCR_OWNER}/swiftmind-ai-frontend:${GIT_SHA} \
  -t ghcr.io/${GHCR_OWNER}/swiftmind-ai-frontend:${VERSION} \
  -t ghcr.io/${GHCR_OWNER}/swiftmind-ai-frontend:latest \
  frontend

# Mandatory secret-layer scan before pushing
docker history --no-trunc ghcr.io/${GHCR_OWNER}/swiftmind-ai-backend:${GIT_SHA} \
  | grep -iE 'AQ\.|AIza|sk-ant|api_key=' && exit 1 || echo "Backend image clean"

# Push immutable SHA tag first, then version and latest
docker push ghcr.io/${GHCR_OWNER}/swiftmind-ai-backend:${GIT_SHA}
docker push ghcr.io/${GHCR_OWNER}/swiftmind-ai-backend:${VERSION}
docker push ghcr.io/${GHCR_OWNER}/swiftmind-ai-backend:latest

docker push ghcr.io/${GHCR_OWNER}/swiftmind-ai-frontend:${GIT_SHA}
docker push ghcr.io/${GHCR_OWNER}/swiftmind-ai-frontend:${VERSION}
docker push ghcr.io/${GHCR_OWNER}/swiftmind-ai-frontend:latest
```

---

## 4. Deploy on a Second Machine (No Source Code Required)

Copy **only** these 4 files to the target host:
1. `docker-compose.yml`
2. `docker-compose.ghcr.yml` (ready to use in repository root)
3. `scripts/ollama-init.sh`
4. `.env` (copied from `.env.example` and edited locally)

Run pull-only deployment pinned to an immutable Git SHA:

```bash
# Optional if packages are private (read:packages scope):
echo "$GHCR_READ_TOKEN" | docker login ghcr.io -u "$GHCR_OWNER" --password-stdin

GHCR_OWNER="<owner>" IMAGE_TAG="<git-sha>" \
  docker compose -f docker-compose.yml -f docker-compose.ghcr.yml pull

GHCR_OWNER="<owner>" IMAGE_TAG="<git-sha>" \
  docker compose -f docker-compose.yml -f docker-compose.ghcr.yml up -d
```

Verify readiness:
```bash
curl http://localhost:8000/health
curl http://localhost:8000/ready
# Open http://localhost:3000
```

---

## 5. Rollback & Backup
- **Rollback**: Switch `IMAGE_TAG` to the previous SHA and rerun `docker compose -f docker-compose.yml -f docker-compose.ghcr.yml up -d`. Named volumes (`swiftmind_qdrant_data`, `swiftmind_ollama_data`, `swiftmind_docs_cache`) remain intact.
- **Backup Qdrant**: Trigger a snapshot via `POST http://localhost:6333/collections/swift_docs/snapshots` instead of touching Docker volumes.

# SwiftMind AI

[![CI/CD — Test & Publish Multi-Arch Images](https://github.com/Priyanshu-Dev-byte/SwiftMind-AI/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/Priyanshu-Dev-byte/SwiftMind-AI/actions/workflows/ci-cd.yml)
[![Docker Multi-Arch](https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-2496ED?logo=docker&logoColor=white)](https://github.com/Priyanshu-Dev-byte/SwiftMind-AI/pkgs/container/swiftmind-ai-backend)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](backend/Dockerfile)
[![License: MIT](https://img.shields.io/badge/Oracle%20Cloud-Always%20Free%20Ready-F80000?logo=oracle&logoColor=white)](docs/ORACLE_CLOUD_DEPLOYMENT.md)

Production-ready, container-orchestrated **Retrieval-Augmented Generation (RAG)** assistant for the official **Swift Programming Language** documentation ([`swiftlang/swift-book`](https://github.com/swiftlang/swift-book) → [`docs.swift.org`](https://docs.swift.org/swift-book/documentation/the-swift-programming-language/)).

Built to demonstrate **CPU-only Docker engineering**, **multi-stage container optimization**, **graceful `HTTP 503` failover**, **grounded RAG with verifiable citations**, and **honest, reproducible benchmarking** on a 16 GB laptop (Intel Core i5-1135G7, Intel Iris Xe — no GPU required).

---

## Architecture

```mermaid
flowchart LR
    U["User Browser"] -->|"HTTP :3000"| FE["Frontend\nReact 19 + Vite + Tailwind\n(nginx-unprivileged, UID 101)"]
    FE -->|"/api/* proxy"| BE["Backend API\nFastAPI + structured JSON logs\n(non-root, UID 10001)"]

    subgraph Init["One-Shot Idempotent Init"]
        OI["ollama-init\n(pull nomic-embed-text\n+ optional local LLM)"]
        ING["ingest\n(swift-book → 949 chunks\n→ embed → upsert)"]
    end

    BE -->|"Embed query (/api/embed)"| OL["Ollama\nnomic-embed-text (768-dim)\n[optional: qwen2.5:1.5b]"]
    BE -->|"Top-5 cosine search"| QD["Qdrant\nswift_docs (949 vectors)"]
    BE -->|"Default Cloud LLM"| GM["Google Gemini API\ngemini-3.5-flash-lite / 3.8-flash"]
    BE -.->|"Optional Cloud"| CL["Anthropic Claude API"]
    BE -.->|"Optional Offline"| OL

    OI --> OL
    ING --> OL
    ING --> QD
```

### Tech Stack
- **Backend**: Python 3.12, FastAPI, Pydantic v2, `httpx`, `qdrant-client`, `google-genai`, `anthropic`
- **Embeddings & Vector DB**: Local Ollama `nomic-embed-text` (768-dim, asymmetric prefixes) + Qdrant (`v1.13.6`, cosine distance)
- **LLM Providers (pluggable via env)**: Google Gemini (**default cloud**), Ollama `qwen2.5:1.5b` (offline CPU), Anthropic Claude (optional), deterministic Mock (tests & load bench)
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, `react-markdown`, `rehype-highlight` (Swift highlighting + copy button), persistent `localStorage` history, clickable inline citations
- **Containers**: Multi-stage `python:3.12-slim` + `nginxinc/nginx-unprivileged:1.27-alpine`, persistent named volumes, healthchecks, restart policies, `no-new-privileges:true`

---

## Measured Benchmark Highlights

All charts are generated directly from raw JSON reports in `benchmark_results/` via `scripts/generate_charts.py` (**zero fabricated numbers**).

### 1. Docker Image Optimization (`-81.4%` Disk · `-84.0%` Transfer)
![Docker Image Size Optimization](docs/charts/docker_image_sizes.svg)

| Image | Disk Usage | Compressed | Layers | Runtime User | Build / Cached Rebuild |
| :--- | ---: | ---: | ---: | :--- | ---: |
| `swiftmind-ai-backend:naive` (`python:3.12`) | **2.05 GB** | **546 MB** | 10 | `root` | `327.45 s` |
| `swiftmind-ai-backend:latest` (`python:3.12-slim`) | **380 MB** (**`5.38×` smaller**) | **87.3 MB** | 8 | `appuser` (`UID 10001`) | `168.08 s` / **`15.07 s`** |
| `swiftmind-ai-frontend:latest` (`nginx-unpriv`) | **74.5 MB** | **21.2 MB** | 11 | `101` (`nginx`) | `125.98 s` |

### 2. Cloud Gemini vs. Local CPU Qwen 2.5 1.5B (Identical 5 Questions)
![Head-to-Head LLM Comparison](docs/charts/llm_comparison_latency_ram.svg)

| Metric | Local `qwen2.5:1.5b` (CPU) | Cloud `gemini-3.5-flash-lite` (Free Tier) |
| :--- | ---: | ---: |
| Canonical Chapter Hit@5 | `5 / 5` (100%) | **`5 / 5` (100%)** |
| Valid Inline `[n]` Citations | `0 / 5` (0%) | **`5 / 5` (100%)** |
| Hallucinated / Invalid Citation Indices | — | **`0`** |
| Mean Retrieval Latency | `902.17 ms` (model swap) | **`79.14 ms`** (`11.4×` faster) |
| Mean Generation Latency | `74.40 s` | **`4.20 s`** (`17.7×` faster) |
| Mean Total Latency | `75.30 s` | **`4.28 s`** (`17.6×` faster) |
| Peak `swiftmind-ollama` RAM | `2.634 GiB / 4 GiB` | **`689.6 MiB / 4 GiB`** (`3.9×` less) |
| Factual Accuracy Note | Accurate on Q1; inverted struct/class ref-counting claim on Q2 | **5/5 accurate**, grounded directly in retrieved chunks |

> **Note on Gemini model selection**: `gemini-3.8-flash` hit upstream `HTTP 504` during live testing (`23–59 s`), while `gemini-3.5-flash-lite` responded in **`1.48 s`** (single prompt probe) and **`4.20 s`** mean for full RAG answers with citations. Both are configurable via `GEMINI_MODEL`.

### 3. 50-Question Infrastructure Stability (`--provider mock`)
![50-Question Memory and Latency](docs/charts/mock_50q_memory_latency.svg)

- **Success rate**: **`50 / 50`** (`0` failures)
- **Retrieval latency**: Mean **`42.99 ms`** · P50 **`40.22 ms`** · P95 **`65.89 ms`** · P99 **`70.37 ms`**
- **Memory delta**: `backend` `+0.50 MiB`, `qdrant` `+1.28 MiB`, `ollama` `+1.00 MiB`, `frontend` `-0.23 MiB` (**total peak `1,116.4 MiB`**)

### 4. Startup, Ingestion & Failover
- **Cold start** (pulls + models + 949-chunk CPU ingestion): **`2,374.3 s`** (`ingest`: **`779.72 s`**, `41` chapters → `949` chunks, `0` split code fences)
- **Warm restart** (`docker compose down && up -d`, persistent volumes): **`35.06 s`** (**`67.7×` faster**; skips pulls & ingestion)
- **Live Qdrant outage simulation**: `docker stop swiftmind-qdrant` → `/ready=503`, `/ask=503`; `docker start` → **recovered in `5.49 s`** with **zero backend restart**
- **Security**: non-root custom containers + `no-new-privileges:true` + **0 secrets** found in `docker history --no-trunc` or repository files

---

## Quick Start

### 1. Configure `.env`
```bash
cp .env.example .env
```
Recommended free-tier cloud config (no paid billing required; key from [Google AI Studio](https://aistudio.google.com/apikey)):
```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```
For **100% offline CPU execution**:
```env
LLM_PROVIDER=ollama
OLLAMA_LLM_MODEL=qwen2.5:1.5b
OLLAMA_PULL_LLM=true
```

### 2. Start the stack
```bash
docker compose up --build -d
```
Open **http://localhost:3000** (API docs: **http://localhost:8000/docs**).

### 3. Zero-Cost Cloud Deployment (Oracle Cloud Always Free · ARM64)
Deploy at **\$0/month** on an Ubuntu `VM.Standard.A1.Flex` ARM64 VM with **prebuilt multi-arch GHCR images**, **Gemini primary LLM**, **local `nomic-embed-text` embeddings**, **optional Qwen (`OLLAMA_PULL_LLM=false`)**, **Nginx per-IP rate limiting**, **Caddy HTTPS + Basic Auth**, and rollback commands:
- Step-by-step guide: [docs/ORACLE_CLOUD_DEPLOYMENT.md](docs/ORACLE_CLOUD_DEPLOYMENT.md)
- Pull-only Compose override: [docker-compose.ghcr.yml](docker-compose.ghcr.yml)
- Manual GHCR SHA-tag publish guide: [docs/deployment-ghcr.md](docs/deployment-ghcr.md)

### 4. Automated CI/CD Pipeline (`.github/workflows/ci-cd.yml`)
On every push and PR to `main`:
1. **`backend-ci`**: `ruff check app tests` + `pytest -m "not integration" -v`
2. **`frontend-ci`**: `npm ci` + `tsc && vite build`
3. **`compose-and-security`**: validates both `docker-compose.yml` and `docker-compose.ghcr.yml` + scans tracked files for secret patterns
4. **`publish-ghcr`** (`push` to `main` / manual dispatch only): builds & pushes **`linux/amd64` + `linux/arm64`** images via Buildx/QEMU to GHCR tagged with `<short-git-sha>` and `latest` using built-in `GITHUB_TOKEN` (no extra secrets required)

---

## AWS Cloud Deployment

SwiftMind AI was deployed on Amazon EC2 using prebuilt multi-architecture Docker images from GitHub Container Registry (GHCR).

### Deployment Environment

| Component | Configuration |
| :--- | :--- |
| Cloud Provider | AWS |
| Region | ap-south-1 (Mumbai) |
| Instance | `m7i-flex.large` |
| Operating System | Amazon Linux 2023 |
| CPU | 2 vCPUs |
| RAM | 8 GB |
| Container Runtime | Docker |
| Orchestration | Docker Compose |
| CI/CD | GitHub Actions |
| Registry | GitHub Container Registry |

### Deployment Evidence

#### AWS EC2 Instance
![AWS EC2](docs/screenshots/aws-ec2.png)

#### Healthy Docker Containers
![Docker](docs/screenshots/docker-containers.png)

#### GitHub Actions Pipeline
![CI/CD](docs/screenshots/github-actions.png)

#### Application Interface
![SwiftMind AI](docs/screenshots/frontend.png)

#### Gemini Response with Citations
![Gemini Response](docs/screenshots/gemini-response.png)

### Deployment Status

Successfully deployed on AWS EC2 with healthy application containers and completed document ingestion.

The EC2 instance is stopped when not in use to conserve AWS credits.

### Demo Video

[Watch Project Demonstration](YOUR_VIDEO_LINK)

---

## API Reference

| Endpoint | Method | Purpose |
| :--- | :--- | :--- |
| `/health` | `GET` | Fast liveness probe (`{"status":"ok","service":"swiftmind-ai"}`) |
| `/ready` | `GET` | Dependency readiness probe (Qdrant chunk count + Ollama model); returns `503` if degraded |
| `/ask` | `POST` | RAG endpoint (`question`, optional `top_k`, `provider`, `history`); returns grounded Markdown answer, numbered citations, and latency breakdown |

---

## Verification & Test Commands

```bash
# Unit tests (no live services or keys required) — 30/30 passed
cd backend && pytest -m "not integration" -v && ruff check app tests

# Live integration tests (requires running stack) — 3/3 passed with GEMINI_API_KEY
cd backend && pytest -m integration -v

# Infrastructure load benchmark (mock LLM, zero API quota used)
python scripts/benchmark.py --questions 50 --provider mock --output benchmark_results/load_test_mock_50.json

# Small head-to-head real LLM benchmarks
python scripts/run_local_llm_bench.py
python scripts/run_gemini_bench.py

# Regenerate SVG charts from measured JSON files
python scripts/generate_charts.py

# Qdrant stop -> HTTP 503 -> automatic recovery test
python scripts/test_qdrant_failover.py
```

---

## Portfolio Documentation
- [PROJECT_AUDIT.md](PROJECT_AUDIT.md) — Full requirement-by-requirement live audit & risk register
- [docs/decisions.md](docs/decisions.md) — 8 Architecture Decision Records (ADRs)
- [docs/ORACLE_CLOUD_DEPLOYMENT.md](docs/ORACLE_CLOUD_DEPLOYMENT.md) — Beginner-friendly **\$0/month** Oracle Cloud Always Free (ARM64) deployment + Caddy HTTPS/Basic Auth + rollback
- [docs/deployment-ghcr.md](docs/deployment-ghcr.md) — GHCR SHA-tagged publish & second-machine deploy guide
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) — 3-minute live interview demo script
- [docs/RESUME_BULLETS.md](docs/RESUME_BULLETS.md) — ATS-friendly résumé bullets from verified measurements
- [INTERVIEW_PREPARATION.md](INTERVIEW_PREPARATION.md) — 30 technical interview Q&As

---

## Known Limitations & Honest Notes
1. **`qwen2.5:1.5b` local tradeoffs**: High latency on CPU (`~75 s`), `0/5` inline `[n]` citation markers, and one factual inversion on structs vs. classes. Keep `gemini-3.5-flash-lite` (or Claude) as default for production fidelity.
2. **`gemini-3.8-flash` transient `504`**: Returned upstream `HTTP 504` on free-tier tests; `gemini-3.5-flash-lite` is reliable and fast (`4.2 s` mean).
3. **Upstream container hardening**: `qdrant/qdrant:v1.13.6` runs as `0:0` and `ollama/ollama:0.6.8` weighs `5.2 GB` (bundled GPU libraries unused on CPU host).
4. **Local `.env` key hygiene**: Always keep `.env` gitignored and rotate any API key pasted into chat or logs.

# Architecture & Engineering Decision Log (`SwiftMind AI`)

## ADR-001: Direct `httpx` + `qdrant-client` + Official SDKs instead of LangChain/LlamaIndex
- **Decision**: Implement the RAG pipeline directly in ~140 lines ([backend/app/rag.py](file:///d:/Programming%20Files/OpenCode/SwiftMind%20AI/backend/app/rag.py)) using `httpx`, `qdrant-client`, `google-genai`, and `anthropic`.
- **Rationale**: Keeps the optimized backend image at **380 MB** (`87.3 MB` compressed), steady runtime RAM at **102.7 MiB**, and failure mapping completely transparent (`HTTP 503` on any dependency outage). Avoids abstraction bloat and version churn.

## ADR-002: Source DocC Markdown (`swiftlang/swift-book`) over HTML Scraping
- **Decision**: Download `swiftlang/swift-book` tarball and parse `TSPL.docc/{GuidedTour,LanguageGuide,ReferenceManual}/*.md` with safe path-traversal checks.
- **Evidence**: Real extraction yielded **41 chapters → 949 chunks**, **0 split code fences**, and **0 leftover DocC directives**, while deterministically preserving canonical `docs.swift.org` URLs and section anchors.
- **Finding**: During live verification against the archive, we discovered the directory is named `ReferenceManual/` (not `ReferenceGuide/`) and fixed it immediately.

## ADR-003: Multi-Stage `python:3.12-slim` + Non-Root Runtime (`UID 10001`)
- **Decision**: Build dependencies into `/opt/venv` inside a builder stage and copy only `/opt/venv` + `app/` into a clean `python:3.12-slim` image running as `appuser` (`UID 10001`), paired with `nginxinc/nginx-unprivileged:1.27-alpine` (`UID 101`) for the frontend and `no-new-privileges:true`.
- **Evidence**:
  - Naive (`python:3.12`, dev deps, root): **2.05 GB** (`546 MB` compressed), **327.45s** build.
  - Optimized (`python:3.12-slim`, non-root): **380 MB** (`87.3 MB` compressed), **168.08s** cold build, **15.07s** cached rebuild (**81.42% smaller disk / 84.01% smaller transfer**).
  - Secret scan across `docker history --no-trunc` confirmed zero API keys baked into layers.

## ADR-004: Local `nomic-embed-text` + Pluggable LLM Layer (Gemini / Claude / Ollama / Mock)
- **Decision**: Always use local Ollama `nomic-embed-text` (768-dim, `search_document:` / `search_query:` task prefixes) with Qdrant so indexing and retrieval are free, private, and reproducible (**42.99 ms** mean retrieval across 50 questions). Support configurable generation providers:
  - `gemini` (default code setting in `.env.example` / `config.py`): `gemini-3.8-flash` via `google-genai`, free-tier eligible.
  - `ollama` (used for offline local verification in `.env`): `qwen2.5:1.5b` (CPU-only, fits comfortably inside `4g` container limit at **2.634 GiB**).
  - `anthropic`: Optional Claude API support.
  - `mock`: Deterministic provider for unit tests and the 50-question infrastructure benchmark.
- **Measured Tradeoff — Small Local LLM Accuracy & Speed**:
  - Across 5 live questions with `qwen2.5:1.5b`: retrieval hit **`5/5`** canonical chapters (`0.73–0.83` cosine score), **but** CPU generation averaged **`74.4s`/question** (`total_mean: 75.3s`), omitted inline `[1]` brackets (`0/5`), and inverted one factual detail on structs vs. classes (claiming structs use reference counting).
  - Conclusion: `qwen2.5:1.5b` proves 100% offline viability on a 16 GB CPU laptop, while **cloud Gemini Flash or Claude** should be preferred when answer fidelity, inline citation formatting, and low latency matter.

## ADR-005: `OLLAMA_MAX_LOADED_MODELS=1` Memory Cap on 16 GB Laptop
- **Decision**: Cap Ollama at `mem_limit: 4g` and `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1`, `OMP_NUM_THREADS=4`.
- **Measured Effect**: Keeps peak Ollama RAM at **`957.3 MiB`** (embeddings only) and **`2.634 GiB`** (`qwen2.5:1.5b` loaded) — safe inside a 16 GB Windows laptop running Docker Desktop (`7.61 GiB` VM).
- **Tradeoff**: Adds **`0.67s – 2.21s`** model-swap latency to retrieval when alternating `nomic-embed-text` ↔ `qwen2.5:1.5b` (vs. **`40.8 ms`** warm retrieval when only `nomic-embed-text` is loaded). Machines with ≥ 24–32 GB RAM can set `OLLAMA_MAX_LOADED_MODELS=2` to eliminate swap latency.

## ADR-006: Fail-Fast `HTTP 503` + Stateless Per-Request Recovery
- **Decision**: Map Qdrant, Ollama, Gemini, and Claude failures to `ServiceUnavailableError` → `HTTP 503` JSON responses with sanitized error messages. Never silently return stale/hallucinated answers when Qdrant is down.
- **Evidence**: Live `docker stop swiftmind-qdrant` immediately produced `/ready=503` and `/ask=503`. `docker start swiftmind-qdrant` restored `/ready=200` and `/ask=200` in **`5.49s`** with **zero backend restart**.

## ADR-007: Externalizing Large Models & Vectors to Named Volumes
- **Decision**: Store Ollama models (`swiftmind_ollama_data`: `1.26 GB`), Qdrant storage (`swiftmind_qdrant_data`: `205.9 MB`), and Swift docs archive (`swiftmind_docs_cache`: `1.74 MB`) in named volumes, gated by idempotent `ollama-init` and `ingest` one-shot jobs.
- **Evidence**: Warm `docker compose down && up -d` completed in **`35.06s`** (vs. **`2,374.3s`** cold start — **`67.7×` faster**) and automatically skipped model downloads and all 949 chunk embeddings.

## ADR-008: Noted Container Hardening Gap (Upstream Images)
- **Observation**: Both custom images run non-root (`backend`: `UID 10001`, `frontend`: `UID 101`) with `no-new-privileges:true`. However, upstream `qdrant/qdrant:v1.13.6` runs as `0:0` and `ollama/ollama:0.6.8` has no non-root `USER` set (and weighs `5.2 GB` disk usage due to bundled GPU runtimes).
- **Mitigation**: All services communicate on an isolated Docker bridge network (`swiftmind_net`), and `backend`/`frontend` enforce non-root + `no-new-privileges:true`.

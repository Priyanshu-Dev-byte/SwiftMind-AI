# SwiftMind AI — ATS-Friendly Résumé Bullet Points

*Every figure below is taken verbatim from live measured outputs in `benchmark_results/` (`2026-12-24` to `2026-12-25`). Zero fabricated numbers.*

### Project Header Option
**SwiftMind AI — Containerized RAG Assistant for Official Swift Documentation** | Python, FastAPI, Qdrant, Ollama, Google Gemini API, React, TypeScript, Docker Compose

### Bullets (Pick 3–5 matching the target role)

**AI Engineer / LLM Engineer**
- Engineered a production RAG pipeline over official `swiftlang/swift-book` DocC Markdown, parsing **41 chapters into 949 semantic chunks** with **0 split code fences** and **0 leftover directives**, preserving canonical `docs.swift.org` anchor URLs.
- Integrated local `nomic-embed-text` embeddings (768-dim, task-prefixed) with Qdrant cosine search, achieving **5/5 (100%)** canonical chapter Hit@5 and **42.99 ms mean retrieval latency** (P95 **65.89 ms**) across a 50-question load benchmark.
- Built a pluggable multi-provider LLM layer (`google-genai`, Anthropic Claude, local Ollama `qwen2.5:1.5b`, and deterministic mock) with sanitized `HTTP 503` error handling, eliminating key leakage across logs and client responses.
- Benchmarked cloud `gemini-3.5-flash-lite` vs. CPU-only `qwen2.5:1.5b` on identical queries, demonstrating **17.6× faster end-to-end latency** (**4.28 s vs. 75.3 s**), **3.9× lower Ollama memory** (**690 MiB vs. 2.63 GiB**), and **5/5 vs. 0/5** valid inline citations with **0 hallucinated indices**.

**DevOps / Cloud / Platform Engineer**
- Reduced backend Docker image size by **81.4% on disk** (**2.05 GB → 380 MB**, `5.38×`) and **84.0% compressed** (**546 MB → 87.3 MB**) using multi-stage `python:3.12-slim` builds, isolated `/opt/venv`, and layer caching (**15.07 s** cached rebuild).
- Hardened custom containers with dedicated non-root users (`UID 10001` FastAPI backend, `UID 101` unprivileged Nginx frontend), `no-new-privileges:true`, strict CPU/RAM limits for 16 GB hosts, and verified **0 secrets** in `docker history` layers.
- Orchestrated a 6-service Docker Compose stack with healthchecks, one-shot idempotent model/ingestion init jobs, and persistent named volumes, slashing warm restart time **67.7×** (**2,374 s cold → 35.06 s warm**).
- Validated production resilience via live Qdrant outage simulation (`HTTP 503` on `/ready` and `/ask`, automatic recovery in **5.49 s** without backend restart) and 50-question stability testing (**50/50 succeeded**, `+0.50 MiB` backend RAM delta).

**Full-Stack / Backend Engineer**
- Built a responsive React 19, TypeScript, Vite, and Tailwind CSS chat interface with Markdown, Swift syntax highlighting, copy-code controls, persistent `localStorage` history, clickable inline `docs.swift.org` citations, and live `/ready` status polling.
- Implemented automated test coverage across **30 passing unit tests** and **3 passing live integration tests**, plus structured JSON logging with `X-Request-ID` tracing and Nginx reverse-proxy routing.

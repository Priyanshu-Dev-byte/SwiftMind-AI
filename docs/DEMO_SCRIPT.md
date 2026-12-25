# SwiftMind AI — 3-Minute Live Demo Script

**Goal**: Show production RAG engineering, Docker optimization, failure recovery, and honest benchmarking in **3 minutes flat**.

---

### [0:00 – 0:30] Hook & Architecture
- Open `README.md` showing the Mermaid architecture diagram and charts.
- Say:
  > "SwiftMind AI is a containerized RAG assistant over the official *Swift Programming Language* book. It runs CPU-only on a 16 GB laptop with zero GPU, indexes 41 chapters into 949 code-block-safe chunks using local `nomic-embed-text` + Qdrant, and supports pluggable Gemini, Claude, and offline Ollama generation."

### [0:30 – 1:05] Live UI & Grounded Citations
- Open **http://localhost:3000** (point to the green **`Ready · 949 chunks`** badge).
- Click **"How do Swift actors prevent data races?"** with `gemini-3.5-flash-lite` active.
- Point out:
  - Fast response (~2–4 s vs ~75 s for local CPU `qwen2.5:1.5b`).
  - Inline clickable `[2]`, `[3]`, `[4]` citation chips linking straight to `docs.swift.org/swift-book/...#Actors`.
  - Clean Markdown + copy-ready Swift syntax highlighting + latency footer (`retrieval ~40 ms`, `gen ~2 s`).

### [1:05 – 1:40] Docker Optimization & Reproducibility
- Run in terminal:
  ```powershell
  docker images --format "table {{.Repository}}:{{.Tag}}\t{{.Size}}" | findstr swiftmind
  docker exec swiftmind-backend id
  ```
- Say:
  > "By switching from full `python:3.12` to a multi-stage `python:3.12-slim` build with isolated `/opt/venv` and no dev tools, the backend dropped from **2.05 GB → 380 MB (-81.4%)**, compressed size from **546 MB → 87.3 MB (-84%)**, cached rebuilds take **15 seconds**, and both custom containers run non-root (`UID 10001` backend, `UID 101` frontend) with `no-new-privileges:true`."

### [1:40 – 2:20] Live Failover & Self-Healing
- Run:
  ```powershell
  docker stop swiftmind-qdrant
  curl -i http://localhost:8000/ready
  docker start swiftmind-qdrant
  ```
- Say:
  > "Instead of silently hallucinating when the vector DB dies, `/ready` and `/ask` immediately return `HTTP 503` with sanitized error JSON. When Qdrant restarts, FastAPI recovers automatically in **5.49 seconds** with zero backend restart — and thanks to persistent named volumes, a warm `docker compose down && up -d` takes **35 seconds** versus 39 minutes cold."

### [2:20 – 3:00] Benchmarks & Honest Engineering Tradeoffs
- Show the two SVG charts (`llm_comparison_latency_ram.svg`, `mock_50q_memory_latency.svg`).
- Say:
  > "I benchmarked infrastructure separately from LLM latency: **50/50** mock queries averaged **43 ms retrieval** with **zero memory leak** (`+0.5 MiB` backend delta). Then on identical 5 Swift questions, cloud `gemini-3.5-flash-lite` beat local `qwen2.5:1.5b` by **17.6×** in latency (**4.3 s vs 75.3 s**), **3.9×** less Ollama RAM (**690 MiB vs 2.63 GiB**), and **5/5 vs 0/5** valid inline citations — while keeping `qwen2.5:1.5b` ready for offline fallback."
- Mention future hardening (pinning upstream non-root images, GitHub Actions CI pushing SHA-tagged GHCR images).

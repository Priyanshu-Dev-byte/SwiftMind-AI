# SwiftMind AI — Live Verification & Project Audit

**Audit Date**: `2026-12-24`  
**Host**: `11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz`, `15.7 GiB RAM`, Intel Iris Xe (CPU-only)  
**Docker Environment**: Docker Engine `29.8.1`, Compose `v5.5.1`, Docker Desktop (`overlayfs`, `8 CPUs`, `7.61 GiB` VM RAM)

---

## 1. Requirements Verification Matrix

| # | Requirement | Status | Measured Evidence |
| :--- | :--- | :--- | :--- |
| 1 | Docker engine connectivity | **PASS** | Engine `29.8.1` connected; existing unrelated volume `wisperflow_bolo-khata-data` preserved untouched |
| 2 | Naive vs. optimized image build & size measurement | **PASS** | Naive: **`2.05 GB`** (`546 MB` compressed, `327.45s`) → Optimized: **`380 MB`** (`87.3 MB` compressed, `168.08s`, **`81.42%` smaller**). Frontend: **`74.5 MB`** (`21.2 MB` compressed) |
| 3 | Full stack started via Docker Compose | **PASS** | `qdrant`, `ollama`, `backend`, `frontend` all **healthy**; `ollama-init` & `ingest` **Exited (0)** |
| 4 | Ollama models pulled & 949 chunks ingested | **PASS** | `nomic-embed-text` (`262 MB`) + `qwen2.5:1.5b` (`941 MB`); **41 chapters → 949 chunks** indexed in **`779.72s`** |
| 5 | `qwen2.5:1.5b` local generation active; Claude/Gemini optional | **PASS** | `/ready` reports `llm_provider: "ollama"`, `llm_model: "qwen2.5:1.5b"`, `llm_configured: true` |
| 6 | Live integration tests (`pytest -m integration`) | **PASS (3/3)** | `test_live_health_and_ready` PASS, `test_live_rag_retrieval_with_mock_llm` PASS, **`test_live_rag_with_gemini_provider` PASS** (`3.85 s` total with `gemini-3.5-flash-lite`) |
| 7 | Real RAG answers, retrieval accuracy & citations | **PASS** | Top-5 hit rate: **`5/5`** (both models). **`gemini-3.5-flash-lite`**: **`5/5`** valid inline `[n]` citations, **`0`** invalid indices, `5/5` factually accurate (`4.28 s` mean). `qwen2.5:1.5b`: `0/5` inline brackets, Q2 struct/class inversion (`75.3 s` mean) |
| 8 | Cold/warm startup, rebuild time, memory & latency | **PASS** | Cold: **`2,374.3s`**; Warm: **`35.06s`** (`67.7×` faster); Cached rebuild: **`15.07s`** |
| 9 | 50-question mock benchmark + 5-question real LLM benchmark | **PASS** | Reported separately in §2 and §3 (`benchmark_results/load_test_mock_50.json`, `benchmark_results/qwen_local_5.json`) |
| 10 | Live Qdrant failover → `HTTP 503` → recovery | **PASS** | `/ready=503`, `/ask=503` when stopped; recovered to **`200`** in **`5.49s`** with **no backend restart** |
| 11 | Persistent volumes, non-root & secret-free layers | **PASS** | Volumes persisted across `down && up -d`; backend UID `10001`, frontend UID `101`, `no-new-privileges:true`; `docker history` secret scan clean |
| 12 | Frontend tested against real backend + screenshots | **PARTIAL** | Reverse proxy (`/`, `/api/health`, `/api/ready`, `/api/ask`) **PASS**. **Visual screenshots NOT captured**: Chrome remote debugging (`DevToolsActivePort`) unavailable |
| 13 | `README.md`, `PROJECT_AUDIT.md`, `docs/decisions.md` | **PASS** | All three populated strictly with measured results |
| 14 | GHCR publishing & second-machine deployment docs | **PASS** | Written in [docs/deployment-ghcr.md](file:///d:/Programming%20Files/OpenCode/SwiftMind%20AI/docs/deployment-ghcr.md) (nothing pushed) |

---

## 2. 50-Question Infrastructure Benchmark (`--provider mock`)

Source: `benchmark_results/load_test_mock_50.json`  
Requests: **`50 / 50` succeeded (`0` failed)**

| Metric | Value |
| :--- | :--- |
| Retrieval latency — Mean | **`42.99 ms`** |
| Retrieval latency — P50 | **`40.22 ms`** |
| Retrieval latency — P95 | **`65.89 ms`** |
| Retrieval latency — P99 | **`70.37 ms`** |
| Wall-clock Mean | **`52.29 ms`** |

| Container | Before (MiB) | After 50 Qs (MiB) | Peak (MiB) | Limit | Delta |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `swiftmind-backend` | 102.20 | 102.70 | 102.70 | 512 MiB | **+0.50 MiB** |
| `swiftmind-qdrant` | 44.88 | 46.16 | 46.25 | 512 MiB | **+1.28 MiB** |
| `swiftmind-ollama` | 956.30 | 957.30 | 957.30 | 4 GiB | **+1.00 MiB** |
| `swiftmind-frontend` | 10.10 | 9.87 | 10.10 | 128 MiB | **-0.23 MiB** |
| **Total Stack Peak** | — | — | **1,116.35 MiB** | — | **No memory leak** |

---

## 3. 5-Question Real Local LLM Benchmark (`qwen2.5:1.5b`)

Source: `benchmark_results/qwen_local_5.json`  
Requests: **`5 / 5` succeeded (`0` failed)**

| Metric | Value |
| :--- | :--- |
| Expected canonical chapter in Top-5 | **`5 / 5` (100%)** |
| Inline `[n]` citation markers present | **`0 / 5`** |
| Retrieval Mean (includes model swap on Q2–Q5) | **`902.17 ms`** (Q1 warm: `40.76 ms`; Q2–Q5 swap: `666–2,207 ms`) |
| Generation Mean (CPU) | **`74,395.89 ms` (`74.4s`)** |
| Total Mean / Min / Max | **`75.3s` / `69.4s` / `81.5s`** |
| Peak `swiftmind-ollama` Memory | **`2.634 GiB / 4 GiB`** (`65.8%`) |

---

## 4. Honest Gaps, Observations & Risks

1. **Automated UI screenshots not captured**: Browser subagent could not attach because Chrome remote debugging (`DevToolsActivePort`) is disabled on the host. No screenshots were fabricated; capture manually at `http://localhost:3000`.
2. **Gemini model availability**: `gemini-3.8-flash` hit upstream `HTTP 504 Gateway Timeout` on free-tier tests (`23–59 s`), whereas `gemini-3.5-flash-lite` succeeded reliably (`1.48 s` single probe, `4.20 s` mean full RAG generation). Live `.env` and `.env.example` use `gemini-3.5-flash-lite` while keeping `GEMINI_MODEL` configurable.
3. **Frontend bug fixes applied during audit**: Fixed nested `<pre><div><pre>` markup in `ChatMessage.tsx` and prevented `linkifyCitations` from matching `[n]` inside inline code spans; also restricted orange badge styling strictly to citation chips.
4. **Secret hygiene**: Recursive regex scan across all committable files and `docker history --no-trunc` found **0 secrets**. `.env` is gitignored; rotate any key previously pasted in chat after testing.
3. **`qwen2.5:1.5b` fidelity & formatting**: The small 1.5B CPU model produced strong retrieval-grounded answers for Concurrency/Actors but ignored inline `[1]` formatting instructions (`0/5`) and inverted one factual claim in Q2 (stating structs use reference counting). Prefer `gemini-3.8-flash` or Claude for high-precision production answers.
4. **Upstream container images**: `qdrant/qdrant:v1.13.6` runs as `0:0` and `ollama/ollama:0.6.8` has no non-root `USER` set and uses `5.2 GB` disk space (bundled GPU libraries unused on CPU-only host).
5. **Minor upstream warning**: `qdrant-client==1.14.2` prints two Python 3.12 `SyntaxWarning` lines for `\&` docstrings inside `models.py` (harmless, upstream library).
6. **Build cache disk usage**: Docker build cache is currently `3.354 GB` (includes `swiftmind-ai-backend:naive` at `2.05 GB`). Left intact so measurements stay inspectable; prune only with approval.

# SwiftMind AI — Technical Interview Preparation (30 Q&As)

*All metrics, architectures, and bugs cited below reflect verified SwiftMind AI runs on an Intel i5-1135G7 / 16 GB RAM CPU-only laptop.*

---

## Section A — RAG Architecture & Retrieval Quality

### 1. Why did you parse `swiftlang/swift-book` DocC Markdown instead of scraping `docs.swift.org` HTML?
Source Markdown inside `TSPL.docc/` avoids brittle CSS selectors, keeps Swift code fences clean, and maps deterministically to canonical `docs.swift.org` URLs and `#Section-Anchor` fragments. Testing against the real archive caught that Swift uses `ReferenceManual/` rather than `ReferenceGuide/`, giving **41 chapters → 949 chunks** with **0 split code fences** and **0 leftover DocC directives**.

### 2. Why did you avoid LangChain or LlamaIndex?
The entire RAG pipeline fits in ~140 lines of readable Python (`rag.py`). Skipping heavyweight orchestration kept the optimized backend image at **380 MB** (`87.3 MB` compressed), runtime RAM at **102 MiB**, error handling completely transparent (`HTTP 503`), and avoided opaque retry loops or breaking wrapper upgrades.

### 3. How does your chunker preserve code blocks and source attribution?
`split_by_headings` tracks fenced-block state (` ``` `) so `#` comments inside Swift code are never mistaken for headings. `split_into_blocks` treats every fenced code block as an indivisible unit, packing paragraphs up to `2,000` chars with `200` chars of overlap. Every chunk carries `title`, `section`, `doc_type`, exact `source_url`, `content_hash`, and a deterministic `uuid5` point ID.

### 4. Why use deterministic UUIDv5 point IDs in Qdrant?
Hashing `source_url + chunk_index + content_hash` with `uuid.uuid5` makes re-ingestion idempotent: repeated upserts overwrite the same point rather than creating duplicate vectors that would crowd out top-5 results.

### 5. Why add `search_document:` and `search_query:` prefixes for `nomic-embed-text`?
`nomic-embed-text` is trained with asymmetric task prefixes. Using `search_document:` during ingestion and `search_query:` at query time aligns query and passage vectors properly, helping achieve **5/5 (100%) canonical chapter Hit@5** (`0.73–0.85` cosine scores).

### 6. Why retrieve `top_k = 5` instead of `top_k = 20`?
Top-5 balances recall against prompt noise and token/latency cost (especially on CPU with `qwen2.5:1.5b` and on free-tier cloud APIs). Across all 5 benchmark questions, `top_k=5` hit the exact canonical chapter **5/5 times** while keeping prompts compact.

### 7. How do you prevent hallucinations in your RAG pipeline?
Three layers: (1) strict `SYSTEM_PROMPT` forbidding facts outside the retrieved context blocks, (2) numbered context formatting requiring inline `[1]`–`[5]` citations, and (3) returning clickable source cards directly from Qdrant payloads rather than letting the LLM invent URLs.

### 8. How did you verify citation correctness objectively?
In `scripts/run_gemini_bench.py`, we strip fenced code blocks, extract every inline `[n]` marker via regex, verify `1 ≤ n ≤ len(citations)` (`invalid_citation_count = 0`), confirm every URL starts with `https://docs.swift.org/`, and manually audit answer claims against chunk snippets. Gemini achieved **5/5 valid inline citations** and **0 hallucinated indices**.

### 9. What happened when you compared local `qwen2.5:1.5b` vs. cloud `gemini-3.5-flash-lite` on the same 5 questions?
Both achieved **5/5** canonical Hit@5, but Gemini was **17.6× faster** (**4.28 s vs 75.3 s**), used **3.9× less Ollama RAM** (**689.6 MiB vs 2.634 GiB**), emitted **5/5 vs 0/5** valid inline `[n]` citations, and avoided `qwen2.5:1.5b`'s factual inversion on Q2 (claiming structs use reference counting).

### 10. Why did `gemini-3.8-flash` fail initially, and how did you resolve it?
On live testing, `gemini-3.8-flash` returned upstream `HTTP 504 Gateway Timeout` twice (cleanly sanitized to `HTTP 503` by our backend). Probing available free-tier models showed `gemini-3.5-flash-lite` responded in **1.48 s** vs **18.64 s** for `gemini-3.6-flash` and **504** for `gemini-3.8-flash`. Switching `GEMINI_MODEL=gemini-3.5-flash-lite` in `.env` fixed it with zero code rebuild.

---

## Section B — Docker, Containers & Optimization

### 11. How did you shrink the backend image by 81.4% (2.05 GB → 380 MB)?
Three changes: (1) switched from full `python:3.12` (Debian build toolchain) to multi-stage `python:3.12-slim`, (2) installed only runtime `requirements.txt` (excluding `pytest`, `ruff`, `respx`) into `/opt/venv` with `--no-cache-dir` and deleted `__pycache__`, and (3) copied only `/opt/venv` + `app/` into the runtime stage. Compressed transfer size dropped **84.0%** (`546 MB → 87.3 MB`).

### 12. Why copy `requirements.txt` before `app/` in the Dockerfile?
Docker layer caching. Dependencies change rarely while application code changes frequently. Keeping `pip install` in an earlier layer lets code-only rebuilds reuse the entire venv layer — measured at **15.07 s** vs **168.08 s** cold build.

### 13. Why do both custom containers run as non-root users?
Least privilege limits blast radius if FastAPI or Nginx is ever compromised. Backend runs as `appuser` (`UID 10001`), frontend uses `nginxinc/nginx-unprivileged:1.27-alpine` (`UID 101`, binding port `8080` instead of privileged `80`), and both set `security_opt: [no-new-privileges:true]`.

### 14. How did you verify no secrets exist inside Docker images?
API keys are never placed in `ARG`, `ENV`, or `COPY` layers — only injected at runtime by Docker Compose from `.env` (gitignored). We verified via `docker history --no-trunc` and a full recursive regex scan (`AQ.*`, `AIza*`, `sk-ant-*`, `ghp_*`) returning **0 matches**.

### 15. Why are `ollama-init` and `ingest` separate one-shot services?
Decoupling initialization (`restart: "no"`) keeps the FastAPI container minimal, prevents race conditions on startup (`service_completed_successfully`), ensures multiple API replicas wouldn't re-ingest simultaneously, and lets cold starts skip already-completed work on restart (**35.06 s warm vs 2,374.3 s cold**).

### 16. How did you healthcheck Qdrant without `curl` inside its image?
Qdrant's slim image omits `curl`/`wget`, so we used bash's built-in `/dev/tcp/127.0.0.1/6333` pseudo-device to send `GET /readyz HTTP/1.0` and assert `200 OK`. Backend uses Python `urllib.request`, Ollama uses `ollama list`, and Nginx uses `wget --spider`.

### 17. What container hardening gap still exists in your stack?
Upstream `qdrant/qdrant:v1.13.6` runs as `0:0` and `ollama/ollama:0.6.8` has no non-root `USER` and weighs **5.2 GB** on disk (unused GPU runtimes). Mitigations: isolated `swiftmind_net` bridge network, explicit CPU/RAM limits, and non-root `no-new-privileges:true` on both custom images.

### 18. How do you deploy this to a second machine without copying source code?
Push SHA-tagged optimized images to GHCR (`docs/deployment-ghcr.md`), copy only `docker-compose.yml`, `docker-compose.ghcr.yml`, `scripts/ollama-init.sh`, and `.env`, then run `docker compose -f docker-compose.yml -f docker-compose.ghcr.yml up -d`.

---

## Section C — Reliability, Performance & System Design

### 19. Explain the difference between `/health` and `/ready` in FastAPI.
`/health` is a fast **liveness** probe (no external calls) confirming Uvicorn's event loop is alive. `/ready` is a **readiness** probe checking Qdrant connectivity, non-empty `swift_docs` collection count (`949`), Ollama reachability, and `nomic-embed-text` availability — returning `503` whenever a dependency degrades.

### 20. What happened during your live Qdrant failure test?
When `docker stop swiftmind-qdrant` ran, `/ready` and `/ask` immediately returned `HTTP 503` with `{"service": "qdrant"}`. After `docker start swiftmind-qdrant`, FastAPI recovered automatically to `HTTP 200` in **5.49 s** with **zero backend restart**, because the client is stateless per request with strict timeouts.

### 21. Why set `OLLAMA_MAX_LOADED_MODELS=1` on a 16 GB laptop?
Windows + Docker Desktop leaves ~`7.6 GiB` for the Linux VM. Keeping both models loaded risks OOM swapping when `qwen2.5:1.5b` alone needs `2.634 GiB` (plus KV/compute buffers). Capping at `1` guarantees stability inside `mem_limit: 4g`, at the measured tradeoff of **0.67–2.21 s** model-swap overhead on retrieval when running local generation.

### 22. How did you verify there were no memory leaks under load?
`scripts/benchmark.py` runs 50 sequential `/ask` calls with `--provider mock` (zero API quota wasted) while sampling `docker stats` every 10 questions. Backend moved only **+0.50 MiB** (`102.2 → 102.7 MiB`), Qdrant **+1.28 MiB**, and Ollama **+1.00 MiB**, confirming flat memory behavior.

### 23. Why run the 50-question benchmark with `--provider mock` separately from real LLM benchmarks?
Mixing cloud/local LLM generation into a 50-question test either exhausts free-tier API quotas or takes >60 minutes on CPU, and masks retrieval/memory regressions behind LLM variance. Separating them cleanly measures retrieval (**42.99 ms mean, P95 65.89 ms**) and container stability independently from LLM synthesis.

### 24. How do you prevent path traversal during tarball extraction in `doc_loader.py`?
Before writing any file from the downloaded `swift-book` tarball, `_is_safe_tar_member` rejects absolute paths and `".."` path segments, and extraction filters strictly to `TSPL.docc/{GuidedTour,LanguageGuide,ReferenceManual}/*.md`.

### 25. Why use Nginx reverse-proxying `/api/` instead of calling `http://localhost:8000` from React?
Proxying `/api/*` → `http://backend:8000/` eliminates cross-origin issues in production, keeps FastAPI off the public host interface in future deployments, enables centralized security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), and avoids baking environment-specific hostnames into static JS bundles.

---

## Section D — Frontend, Security & Production Next Steps

### 26. What frontend bugs did you catch during your code audit?
Two real bugs in `ChatMessage.tsx`: (1) `CodeBlock` rendered a `<pre>` inside `ReactMarkdown`'s outer `<pre>` (fixed via `pre: ({ children }) => <>{children}</>`), and (2) `linkifyCitations` matched `[1]` inside inline code spans like `` `items[1]` `` (fixed by splitting on both fenced and inline code spans before linkifying). Also refined link styling so only `[n]` chips render as orange badges.

### 27. How does `GeminiLLMProvider` handle multi-turn history and errors?
It maps SwiftMind's `"assistant"` role to Gemini's required `"model"` role via `types.Content`, enforces both SDK `HttpOptions(timeout=ms)` and `asyncio.wait_for`, maps `401`/`403`/`404`/`429`/`5xx`/timeouts/empty responses cleanly to `ServiceUnavailableError` (`HTTP 503`), and never echoes raw SDK exception text or `self._api_key`.

### 28. If the user pasted an API key into chat or a log during development, what should happen?
Never write it to tracked files, README, artifacts, or image layers; keep it exclusively in gitignored `.env`, verify with a repo-wide regex scan, and **rotate the key** in Google AI Studio if it was ever shared outside `.env`.

### 29. How would you scale SwiftMind AI to 1,000 concurrent users?
Replace local Ollama CPU embeddings with batched GPU inference or a hosted embedding service; move Qdrant to clustered mode with payload indexing and HNSW tuning; add Redis semantic response caching for frequent Swift questions; run multiple stateless FastAPI workers behind an ingress load balancer with HPA on CPU/latency; and add a CI/CD GitHub Actions workflow pushing signed SHA-tagged images to GHCR.

### 30. What evaluation metrics would you add next beyond Hit@5 and inline citation validity?
Add an automated golden-dataset eval suite (e.g., 50 curated Swift Q&A pairs) measuring **MRR/NDCG@5** for retrieval, **faithfulness / entailment** via an LLM-as-a-judge checking every claim against retrieved chunks, **answer completeness**, and **TTFT (time to first token)** once SSE streaming is added.

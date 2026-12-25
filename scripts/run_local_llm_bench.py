"""Run a small real local LLM (Ollama qwen2.5:1.5b) RAG benchmark and verify citations."""

import json
import statistics
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

QUESTIONS = [
    "How do Swift actors prevent data races?",
    "What is the difference between a struct and a class in Swift?",
    "When should I use weak vs unowned references in ARC?",
    "How does optional chaining work in Swift?",
    "What are associated types in Swift protocols?",
]

EXPECTED_SLUGS = [
    "concurrency",
    "classesandstructures",
    "automaticreferencecounting",
    "optionalchaining",
    "generics",
]

OUT_PATH = Path("benchmark_results/qwen_local_5.json")
CONTAINERS = ["swiftmind-backend", "swiftmind-qdrant", "swiftmind-ollama", "swiftmind-frontend"]


def docker_mem() -> dict[str, str]:
    res = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{.Name}}|{{.MemUsage}}", *CONTAINERS],
        capture_output=True,
        text=True,
        check=False,
    )
    out: dict[str, str] = {}
    for line in res.stdout.strip().splitlines():
        if "|" in line:
            name, mem = line.split("|", 1)
            out[name] = mem
    return out


def main() -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    mem_before = docker_mem()
    items = []
    retrieval_ms = []
    generation_ms = []
    total_ms = []

    with httpx.Client(base_url="http://localhost:8000", timeout=240.0) as client:
        for i, (q, expected_slug) in enumerate(zip(QUESTIONS, EXPECTED_SLUGS, strict=True), start=1):
            t0 = time.perf_counter()
            r = client.post("/ask", json={"question": q, "top_k": 5, "provider": "ollama"})
            wall_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            assert r.status_code == 200, f"Q{i} failed HTTP {r.status_code}: {r.text}"
            body = r.json()
            cites = body["citations"]
            top_hit_match = any(expected_slug in c["source_url"].lower() for c in cites)
            has_inline_cite = any(f"[{c['index']}]" in body["answer"] for c in cites)

            retrieval_ms.append(body["retrieval_ms"])
            generation_ms.append(body["generation_ms"])
            total_ms.append(body["total_ms"])

            print(
                f"  [Q{i}/5] ret={body['retrieval_ms']:.1f}ms | gen={body['generation_ms']:.1f}ms | "
                f"total={body['total_ms']:.1f}ms | expected_in_top5={top_hit_match} | inline_cite={has_inline_cite}"
            )
            items.append(
                {
                    "question": q,
                    "expected_slug": expected_slug,
                    "expected_in_top5": top_hit_match,
                    "has_inline_citation": has_inline_cite,
                    "wall_ms": wall_ms,
                    "response": body,
                }
            )

    mem_after = docker_mem()
    summary = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "provider": "ollama",
        "model": "qwen2.5:1.5b",
        "questions": len(items),
        "expected_slug_hit_rate_at_5": f"{sum(1 for x in items if x['expected_in_top5'])}/{len(items)}",
        "inline_citation_rate": f"{sum(1 for x in items if x['has_inline_citation'])}/{len(items)}",
        "latency_ms": {
            "retrieval_mean": round(statistics.mean(retrieval_ms), 2),
            "generation_mean": round(statistics.mean(generation_ms), 2),
            "total_mean": round(statistics.mean(total_ms), 2),
            "total_min": round(min(total_ms), 2),
            "total_max": round(max(total_ms), 2),
        },
        "memory_before": mem_before,
        "memory_after": mem_after,
        "results": items,
    }
    OUT_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[local-bench] Saved to {OUT_PATH}")
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

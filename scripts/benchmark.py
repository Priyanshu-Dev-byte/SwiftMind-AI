"""Benchmark suite for SwiftMind AI: 50-question load test + container memory profiling.

Usage:
    python scripts/benchmark.py --questions 50 --provider mock
"""

import argparse
import json
import statistics
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

SAMPLE_QUESTIONS = [
    "How do Swift actors prevent data races?",
    "What is the difference between a struct and a class in Swift?",
    "How does automatic reference counting (ARC) work?",
    "When should I use weak vs unowned references?",
    "How do optionals and optional chaining work in Swift?",
    "What is the difference between guard let and if let?",
    "How do async and await work in Swift concurrency?",
    "What is structured concurrency and how do task groups work?",
    "Explain Swift protocols and protocol conformance.",
    "What are associated types in Swift protocols?",
    "How do generics and generic constraints work?",
    "What is an opaque return type using the some keyword?",
    "How do property wrappers work in Swift?",
    "Explain trailing closures and escaping closures.",
    "How does error handling with do-try-catch work?",
    "What is the difference between try, try?, and try!?",
    "How do enumerations with associated values work?",
    "Explain raw values in Swift enums.",
    "How do computed properties differ from stored properties?",
    "What are property observers (willSet and didSet)?",
    "How does method dispatch work with extensions?",
    "What are access control levels in Swift (open, public, internal, fileprivate, private)?",
    "How do subscripts work in Swift?",
    "Explain type casting with is, as?, and as!.",
    "What is the difference between Any and AnyObject?",
    "How do dictionaries handle missing keys?",
    "How do sets differ from arrays in Swift?",
    "Explain value semantics and copy-on-write behavior.",
    "How do initializers and designated vs convenience init work?",
    "What is two-phase initialization in Swift?",
    "How do failable initializers work?",
    "When should I use deinitializers in Swift?",
    "Explain capturing values in closures and capture lists.",
    "How do autoclosures work?",
    "What is Sendable in Swift concurrency?",
    "How do main actor annotations work?",
    "Explain throwing functions and rethrows.",
    "How do defer statements execute in Swift?",
    "How does pattern matching work in switch statements?",
    "What are where clauses in switch and generics?",
    "How do nested types work in Swift?",
    "Explain operator overloading and custom operators.",
    "What are key paths in Swift?",
    "How does string interpolation work and how are Strings indexed?",
    "Explain tuples and decomposing tuples.",
    "How do variadic parameters and in-out parameters work?",
    "What is protocol inheritance and protocol composition?",
    "Explain conditional conformance in Swift extensions.",
    "How do memory safety rules prevent conflicting access?",
    "What are result builders or macros mentioned in the language guide?",
]


def parse_mem_mib(mem_str: str) -> float:
    """Parse docker stats MemUsage left side like '123.4MiB / 512MiB' into MiB."""
    used = mem_str.split("/")[0].strip()
    if used.endswith("GiB"):
        return float(used[:-3]) * 1024.0
    if used.endswith("MiB"):
        return float(used[:-3])
    if used.endswith("KiB"):
        return float(used[:-3]) / 1024.0
    if used.endswith("B"):
        return float(used[:-1]) / (1024.0 * 1024.0)
    return 0.0


def collect_docker_stats(containers: list[str]) -> dict[str, dict[str, Any]]:
    """Snapshot memory & CPU usage for SwiftMind containers via docker stats."""
    cmd = [
        "docker",
        "stats",
        "--no-stream",
        "--format",
        "{{.Name}}|{{.MemUsage}}|{{.MemPerc}}|{{.CPUPerc}}",
        *containers,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    stats: dict[str, dict[str, Any]] = {}
    if result.returncode != 0:
        return stats
    for line in result.stdout.strip().splitlines():
        parts = line.split("|")
        if len(parts) != 4:
            continue
        name, mem_usage, mem_perc, cpu_perc = parts
        stats[name] = {
            "mem_usage_raw": mem_usage,
            "mem_mib": round(parse_mem_mib(mem_usage), 2),
            "mem_percent": mem_perc,
            "cpu_percent": cpu_perc,
        }
    return stats


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return round(sorted_vals[idx], 2)


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark SwiftMind AI across N questions.")
    parser.add_argument("--url", default="http://localhost:8000", help="Backend API base URL")
    parser.add_argument("--questions", type=int, default=50, help="Number of questions to execute")
    parser.add_argument("--provider", default="mock", help="LLM provider to use during load test")
    parser.add_argument(
        "--delay-seconds",
        type=float,
        default=0.0,
        help="Optional pause between requests (useful for free-tier API rate limits)",
    )
    parser.add_argument("--output", default="benchmark_results/load_test.json", help="JSON output path")
    parser.add_argument(
        "--containers",
        nargs="+",
        default=["swiftmind-backend", "swiftmind-qdrant", "swiftmind-ollama", "swiftmind-frontend"],
    )
    args = parser.parse_args()

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"[benchmark] Capturing baseline container memory...")
    mem_before = collect_docker_stats(args.containers)
    mem_samples: list[dict[str, Any]] = []

    retrieval_ms: list[float] = []
    generation_ms: list[float] = []
    total_ms: list[float] = []
    wall_ms: list[float] = []
    failures = 0

    with httpx.Client(base_url=args.url, timeout=60.0) as client:
        for i in range(args.questions):
            question = SAMPLE_QUESTIONS[i % len(SAMPLE_QUESTIONS)]
            t0 = time.perf_counter()
            try:
                res = client.post(
                    "/ask",
                    json={"question": question, "top_k": 5, "provider": args.provider},
                )
                elapsed = (time.perf_counter() - t0) * 1000.0
                if res.status_code != 200:
                    failures += 1
                    print(f"  [{i+1}/{args.questions}] FAIL HTTP {res.status_code}: {res.text[:120]}")
                    continue
                body = res.json()
                retrieval_ms.append(float(body["retrieval_ms"]))
                generation_ms.append(float(body["generation_ms"]))
                total_ms.append(float(body["total_ms"]))
                wall_ms.append(elapsed)
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print(f"  [{i+1}/{args.questions}] ERROR: {exc}")

            if (i + 1) % 10 == 0 or (i + 1) == args.questions:
                snap = collect_docker_stats(args.containers)
                mem_samples.append({"after_question": i + 1, "stats": snap})
                backend_mib = snap.get("swiftmind-backend", {}).get("mem_mib", "n/a")
                qdrant_mib = snap.get("swiftmind-qdrant", {}).get("mem_mib", "n/a")
                ollama_mib = snap.get("swiftmind-ollama", {}).get("mem_mib", "n/a")
                print(
                    f"  [{i+1}/{args.questions}] retrieval={retrieval_ms[-1]:.1f}ms | "
                    f"backend={backend_mib}MiB qdrant={qdrant_mib}MiB ollama={ollama_mib}MiB"
                )

            if args.delay_seconds > 0 and i + 1 < args.questions:
                time.sleep(args.delay_seconds)

    mem_after = collect_docker_stats(args.containers)

    peak_mem: dict[str, float] = {}
    for name in args.containers:
        vals = [mem_before.get(name, {}).get("mem_mib", 0.0)]
        for s in mem_samples:
            if name in s["stats"]:
                vals.append(s["stats"][name]["mem_mib"])
        peak_mem[name] = round(max(vals), 2)

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "url": args.url,
        "provider": args.provider,
        "questions_requested": args.questions,
        "questions_succeeded": len(total_ms),
        "questions_failed": failures,
        "latency_ms": {
            "retrieval_mean": round(statistics.mean(retrieval_ms), 2) if retrieval_ms else 0.0,
            "retrieval_p50": percentile(retrieval_ms, 50),
            "retrieval_p95": percentile(retrieval_ms, 95),
            "retrieval_p99": percentile(retrieval_ms, 99),
            "total_mean": round(statistics.mean(total_ms), 2) if total_ms else 0.0,
            "total_p50": percentile(total_ms, 50),
            "total_p95": percentile(total_ms, 95),
            "wall_mean": round(statistics.mean(wall_ms), 2) if wall_ms else 0.0,
        },
        "memory_before_mib": {k: v.get("mem_mib") for k, v in mem_before.items()},
        "memory_after_mib": {k: v.get("mem_mib") for k, v in mem_after.items()},
        "memory_peak_mib": peak_mem,
        "samples": mem_samples,
    }

    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[benchmark] Saved report to {out_path}")
    print(json.dumps({k: v for k, v in report.items() if k != "samples"}, indent=2))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

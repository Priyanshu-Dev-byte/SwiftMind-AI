"""Measure naive vs optimized Docker image sizes and cold/warm startup times.

Run with Docker Desktop running from the repository root:
    python scripts/measure_images_and_startup.py
"""

import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

OUT_PATH = Path("benchmark_results/docker_metrics.json")


def run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, check=True, capture_output=True, text=True)
    return res.stdout.strip()


def image_size_bytes(tag: str) -> int:
    out = run(["docker", "image", "inspect", tag, "--format", "{{.Size}}"])
    return int(out)


def wait_for_ready(url: str = "http://localhost:8000/ready", timeout_s: int = 300) -> float:
    t0 = time.perf_counter()
    with httpx.Client(timeout=5.0) as client:
        while time.perf_counter() - t0 < timeout_s:
            try:
                r = client.get(url)
                if r.status_code == 200:
                    return round(time.perf_counter() - t0, 2)
            except Exception:  # noqa: BLE001
                pass
            time.sleep(1.5)
    raise TimeoutError(f"Service at {url} did not become ready within {timeout_s}s")


def main() -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    metrics: dict[str, object] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }

    print("[metrics] Building naive baseline backend image (single-stage python:3.12)...")
    run(["docker", "build", "-f", "backend/Dockerfile.naive", "-t", "swiftmind-ai-backend:naive", "backend"])
    naive_bytes = image_size_bytes("swiftmind-ai-backend:naive")

    print("[metrics] Building optimized backend image (multi-stage python:3.12-slim)...")
    run(["docker", "build", "-f", "backend/Dockerfile", "-t", "swiftmind-ai-backend:latest", "backend"])
    opt_bytes = image_size_bytes("swiftmind-ai-backend:latest")

    print("[metrics] Building optimized frontend image (multi-stage node:22-alpine -> nginx-unprivileged)...")
    run(["docker", "build", "-f", "frontend/Dockerfile", "-t", "swiftmind-ai-frontend:latest", "frontend"])
    fe_bytes = image_size_bytes("swiftmind-ai-frontend:latest")

    reduction_pct = round((1.0 - (opt_bytes / naive_bytes)) * 100.0, 2)
    metrics["image_sizes"] = {
        "backend_naive_bytes": naive_bytes,
        "backend_naive_mb": round(naive_bytes / (1024 * 1024), 2),
        "backend_optimized_bytes": opt_bytes,
        "backend_optimized_mb": round(opt_bytes / (1024 * 1024), 2),
        "backend_reduction_percent": reduction_pct,
        "frontend_optimized_bytes": fe_bytes,
        "frontend_optimized_mb": round(fe_bytes / (1024 * 1024), 2),
    }
    print(
        f"[metrics] Backend size: {naive_bytes / (1024*1024):.2f} MB -> "
        f"{opt_bytes / (1024*1024):.2f} MB ({reduction_pct}% smaller)"
    )

    # Check non-root user inside optimized backend image
    whoami = run(["docker", "run", "--rm", "--entrypoint", "whoami", "swiftmind-ai-backend:latest"])
    uid_info = run(["docker", "run", "--rm", "--entrypoint", "id", "swiftmind-ai-backend:latest"])
    metrics["backend_runtime_user"] = {"whoami": whoami, "id": uid_info}
    print(f"[metrics] Backend runtime user: {uid_info}")

    # Cold start (includes model pull + full Swift docs ingestion on fresh volumes)
    print("[metrics] Measuring cold startup (docker compose up --build -d)...")
    t_cold = time.perf_counter()
    subprocess.run(["docker", "compose", "up", "--build", "-d"], check=True)
    cold_ready_extra = wait_for_ready("http://localhost:8000/ready", timeout_s=600)
    cold_total_s = round(time.perf_counter() - t_cold, 2)
    print(f"[metrics] Cold startup to /ready=200: {cold_total_s}s (poll wait {cold_ready_extra}s)")

    # Warm restart (volumes already hold Ollama model + Qdrant vectors + docs cache)
    print("[metrics] Measuring warm startup (docker compose down && docker compose up -d)...")
    subprocess.run(["docker", "compose", "down"], check=True)
    t_warm = time.perf_counter()
    subprocess.run(["docker", "compose", "up", "-d"], check=True)
    warm_ready_extra = wait_for_ready("http://localhost:8000/ready", timeout_s=180)
    warm_total_s = round(time.perf_counter() - t_warm, 2)
    print(f"[metrics] Warm startup to /ready=200: {warm_total_s}s (poll wait {warm_ready_extra}s)")

    metrics["startup_seconds"] = {
        "cold_total_to_ready": cold_total_s,
        "warm_total_to_ready": warm_total_s,
    }

    OUT_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"[metrics] Saved Docker metrics to {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

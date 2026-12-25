"""End-to-end Qdrant failover & recovery verification script.

Verifies:
1. Healthy baseline: GET /ready -> 200, POST /ask -> 200
2. Stop Qdrant container -> GET /ready -> 503, POST /ask -> 503
3. Restart Qdrant container -> wait for recovery -> GET /ready -> 200, POST /ask -> 200
"""

import json
import subprocess
import sys
import time
from pathlib import Path

import httpx

BASE_URL = "http://localhost:8000"
QDRANT_CONTAINER = "swiftmind-qdrant"
OUT_PATH = Path("benchmark_results/qdrant_failover.json")


def run_docker(args: list[str]) -> None:
    subprocess.run(["docker", *args], check=True)


def main() -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    results: dict[str, object] = {}

    with httpx.Client(base_url=BASE_URL, timeout=15.0) as client:
        # 1. Baseline healthy check
        r_ready = client.get("/ready")
        r_ask = client.post("/ask", json={"question": "What are Swift optionals?", "provider": "mock"})
        assert r_ready.status_code == 200, f"Expected baseline /ready 200, got {r_ready.status_code}"
        assert r_ask.status_code == 200, f"Expected baseline /ask 200, got {r_ask.status_code}"
        results["baseline"] = {"ready_status": r_ready.status_code, "ask_status": r_ask.status_code}
        print("[failover] 1. Baseline healthy: /ready=200, /ask=200")

        # 2. Stop Qdrant
        print(f"[failover] 2. Stopping {QDRANT_CONTAINER}...")
        run_docker(["stop", QDRANT_CONTAINER])
        t_down = time.perf_counter()

        r_ready_down = client.get("/ready")
        r_ask_down = client.post("/ask", json={"question": "What are Swift optionals?", "provider": "mock"})
        print(f"[failover]    While Qdrant stopped: /ready={r_ready_down.status_code}, /ask={r_ask_down.status_code}")
        results["during_outage"] = {
            "ready_status": r_ready_down.status_code,
            "ready_body": r_ready_down.json(),
            "ask_status": r_ask_down.status_code,
            "ask_body": r_ask_down.json(),
        }
        assert r_ready_down.status_code == 503, f"Expected /ready 503, got {r_ready_down.status_code}"
        assert r_ask_down.status_code == 503, f"Expected /ask 503, got {r_ask_down.status_code}"

        # 3. Start Qdrant and measure recovery time
        print(f"[failover] 3. Restarting {QDRANT_CONTAINER}...")
        t_restart = time.perf_counter()
        run_docker(["start", QDRANT_CONTAINER])

        recovered = False
        recovery_s = 0.0
        for attempt in range(30):
            try:
                chk = client.get("/ready")
                if chk.status_code == 200:
                    recovery_s = round(time.perf_counter() - t_restart, 2)
                    recovered = True
                    break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(1.0)

        assert recovered, "Backend did not recover to /ready=200 within 30s"
        r_ask_rec = client.post("/ask", json={"question": "What are Swift optionals?", "provider": "mock"})
        assert r_ask_rec.status_code == 200, f"Expected recovered /ask 200, got {r_ask_rec.status_code}"
        total_outage_s = round(time.perf_counter() - t_down, 2)
        print(f"[failover]    Recovered in {recovery_s}s: /ready=200, /ask=200 (no backend restart!)")
        results["recovery"] = {
            "recovery_seconds_after_start": recovery_s,
            "total_test_outage_seconds": total_outage_s,
            "ready_status": 200,
            "ask_status": r_ask_rec.status_code,
        }

    OUT_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"[failover] Saved failover report to {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

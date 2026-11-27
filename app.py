import os
import random
import threading
import time

from fastapi import FastAPI, HTTPException
from flagsmith import Flagsmith

app = FastAPI(title="CanaryGuard Inference Router")

flagsmith = Flagsmith(
    environment_key=os.environ["FLAGSMITH_ENVIRONMENT_KEY"],
    enable_local_evaluation=True,
    environment_refresh_interval_seconds=3,
)

stats = {
    "v1_stable": {"requests": 0, "errors": 0, "total_ms": 0.0},
    "v2_canary": {"requests": 0, "errors": 0, "total_ms": 0.0},
}
stats_lock = threading.Lock()
INJECT_CANARY_BUG = False


@app.post("/infer/{user_id}")
def run_inference(user_id: str):
    flags = flagsmith.get_identity_flags(identifier=user_id)
    variant = flags.get_feature_value("inference_router") or "v1_stable"
    if variant not in stats:
        raise HTTPException(
            status_code=502,
            detail=f"Unexpected inference_router variant: {variant}",
        )

    start = time.perf_counter()
    is_error = False

    if variant == "v2_canary":
        time.sleep(random.uniform(0.015, 0.025))
        if INJECT_CANARY_BUG and random.random() < 0.45:
            is_error = True
    else:
        time.sleep(random.uniform(0.065, 0.085))

    elapsed_ms = (time.perf_counter() - start) * 1000
    with stats_lock:
        stats[variant]["requests"] += 1
        stats[variant]["total_ms"] += elapsed_ms
        if is_error:
            stats[variant]["errors"] += 1

    return {
        "user_id": user_id,
        "variant": variant,
        "latency_ms": round(elapsed_ms, 1),
        "status": "error" if is_error else "ok",
    }


@app.post("/simulate-fault/{enabled}")
def toggle_fault(enabled: bool):
    global INJECT_CANARY_BUG
    INJECT_CANARY_BUG = enabled
    return {"canary_bug_active": INJECT_CANARY_BUG}


@app.get("/metrics")
def get_metrics():
    with stats_lock:
        summary = {}
        for variant, values in stats.items():
            requests = values["requests"]
            summary[variant] = {
                "requests": requests,
                "error_rate": round((values["errors"] / requests) * 100, 2)
                if requests
                else 0.0,
                "avg_latency_ms": round(values["total_ms"] / requests, 1)
                if requests
                else 0.0,
            }
        return summary


@app.post("/metrics/reset")
def reset_metrics():
    with stats_lock:
        for variant in stats:
            stats[variant] = {"requests": 0, "errors": 0, "total_ms": 0.0}
    return {"status": "reset"}
import json
import shutil
import subprocess
import time

import requests

API_URL = "http://127.0.0.1:8000"
FLAG_NAME = "inference_router"
VARIANT_ID = 38318
ROLLOUT_STAGES = [10, 25, 50, 100]
ERROR_THRESHOLD = 5.0
MIN_CANARY_REQUESTS = 5
MONITOR_WINDOWS = 5
MONITOR_INTERVAL_SECONDS = 3
FLAGSMITH_BIN = shutil.which("flagsmith")


def run_cli(args: list[str]) -> str:
    if FLAGSMITH_BIN is None:
        raise RuntimeError("Flagsmith CLI was not found on PATH.")

    try:
        result = subprocess.run(
            [FLAGSMITH_BIN] + args,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Flagsmith CLI timed out after 15 seconds.") from exc

    if result.returncode != 0:
        details = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(
            f"Flagsmith CLI failed with exit code {result.returncode}: {details}"
        )
    return result.stdout.strip()


def set_canary_weight(weight: int):
    run_cli(
        [
            "--yes",
            "flag",
            "update",
            FLAG_NAME,
            "--weight",
            f"{VARIANT_ID}={weight}",
        ]
    )
    print(
        f"[Flagsmith CLI] Updated '{FLAG_NAME}' -> "
        f"v2_canary={weight}%, v1_stable={100 - weight}%",
        flush=True,
    )


def get_metrics() -> dict:
    try:
        response = requests.get(f"{API_URL}/metrics", timeout=3)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not read live router metrics: {exc}") from exc
    return response.json()


def assess_metrics(metrics: dict) -> dict:
    canary = metrics["v2_canary"]
    stable = metrics["v1_stable"]
    latency_improvement_ms = round(
        stable["avg_latency_ms"] - canary["avg_latency_ms"], 1
    )

    if canary["requests"] < MIN_CANARY_REQUESTS:
        recommendation = "hold"
        rationale = (
            f"Only {canary['requests']} canary requests; "
            f"at least {MIN_CANARY_REQUESTS} are required for a useful error-rate sample."
        )
    elif canary["error_rate"] > ERROR_THRESHOLD:
        recommendation = "rollback"
        rationale = (
            f"Canary errors are {canary['error_rate']}%, above the "
            f"{ERROR_THRESHOLD}% safety threshold."
        )
    elif latency_improvement_ms > 0:
        recommendation = "promote"
        rationale = (
            f"Canary latency is {latency_improvement_ms} ms faster than stable, "
            f"with a {canary['error_rate']}% canary error rate under the "
            f"{ERROR_THRESHOLD}% threshold."
        )
    else:
        recommendation = "hold"
        rationale = (
            "The canary has not demonstrated a latency improvement over stable; "
            "hold exposure and investigate."
        )

    return {
        "recommendation": recommendation,
        "canary_requests": canary["requests"],
        "canary_error_rate_pct": canary["error_rate"],
        "error_threshold_pct": ERROR_THRESHOLD,
        "stable_avg_latency_ms": stable["avg_latency_ms"],
        "canary_avg_latency_ms": canary["avg_latency_ms"],
        "latency_improvement_ms": latency_improvement_ms,
        "rationale": rationale,
    }


def print_decision(metrics: dict, stage: int):
    decision = assess_metrics(metrics)
    print(
        f"\n[CanaryGuard risk assessment before {stage}% stage]\n"
        + json.dumps(decision, indent=2),
        flush=True,
    )
    return decision


def emergency_rollback(reason: str, metrics: dict):
    print(f"\n[CRITICAL ALERT] {reason}", flush=True)
    print(
        "[CanaryGuard] Executing autonomous kill-switch rollback to 0% canary...",
        flush=True,
    )
    set_canary_weight(0)
    print(
        "[CanaryGuard post-mortem]\n"
        + json.dumps(
            {
                "incident": reason,
                "action": "set v2_canary weight to 0%",
                "metrics": metrics,
            },
            indent=2,
        ),
        flush=True,
    )
    print(
        "[CanaryGuard] Rollback complete. Production traffic restored to v1_stable.",
        flush=True,
    )


def operator_approved(stage: int, decision: dict) -> bool:
    prompt = (
        f"Promote '{FLAG_NAME}' canary to {stage}% traffic? "
        f"Recommendation: {decision['recommendation']}. "
        "Approve? (y/n): "
    )
    return input(prompt).strip().lower() == "y"


def main():
    print(
        f"CanaryGuard initialized | Flag: '{FLAG_NAME}' | Variant ID: {VARIANT_ID}",
        flush=True,
    )
    latest_metrics = get_metrics()

    for stage in ROLLOUT_STAGES:
        decision = print_decision(latest_metrics, stage)
        if (
            decision["recommendation"] == "rollback"
            and decision["canary_requests"] >= MIN_CANARY_REQUESTS
        ):
            emergency_rollback(decision["rationale"], latest_metrics)
            return

        print(
            f"[HUMAN APPROVAL GATE] Review the risk assessment before authorizing "
            f"the {stage}% rollout.",
            flush=True,
        )
        if not operator_approved(stage, decision):
            print("[CanaryGuard] Promotion halted by operator.", flush=True)
            break

        try:
            reset_response = requests.post(f"{API_URL}/metrics/reset", timeout=3)
            reset_response.raise_for_status()
        except requests.RequestException as exc:
            raise RuntimeError(f"Could not reset router metrics: {exc}") from exc

        set_canary_weight(stage)

        print(
            f"[CanaryGuard] Waiting 5s for SDK local-evaluation sync, "
            f"then monitoring the {stage}% rollout...",
            flush=True,
        )
        time.sleep(5)

        for tick in range(1, MONITOR_WINDOWS + 1):
            time.sleep(MONITOR_INTERVAL_SECONDS)
            latest_metrics = get_metrics()
            canary = latest_metrics["v2_canary"]
            stable = latest_metrics["v1_stable"]
            print(
                f"  [Window {tick}/5] Stable: {stable['requests']} reqs ({stable['error_rate']}% err, {stable['avg_latency_ms']}ms) | "
                f"Canary: {canary['requests']} reqs ({canary['error_rate']}% err, {canary['avg_latency_ms']}ms)",
                flush=True,
            )

            if (
                canary["requests"] >= MIN_CANARY_REQUESTS
                and canary["error_rate"] > ERROR_THRESHOLD
            ):
                emergency_rollback(
                    f"Canary error rate reached {canary['error_rate']}% "
                    f"with {canary['requests']} requests "
                    f"(threshold: {ERROR_THRESHOLD}%).",
                    latest_metrics,
                )
                return

    print("\n[CanaryGuard] Progressive rollout completed safely.", flush=True)


if __name__ == "__main__":
    main()
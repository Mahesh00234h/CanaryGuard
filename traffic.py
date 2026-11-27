import time
import uuid

import requests

while True:
    uid = f"user_{uuid.uuid4().hex[:8]}"
    try:
        response = requests.post(
            f"http://127.0.0.1:8000/infer/{uid}", timeout=2
        )
        response.raise_for_status()
        result = response.json()
        status = result["status"].upper()
        print(
            f"{uid:15s} | {result['variant']:10s} | "
            f"{result['latency_ms']:6.1f} ms | {status}",
            flush=True,
        )
    except requests.RequestException as exc:
        print(f"Waiting for router | {exc}", flush=True)
    time.sleep(0.2)
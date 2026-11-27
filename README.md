<div align="center">

# CanaryGuard

**Autonomous Progressive Rollouts & Instant Kill-Switch Protection for AI Inference Routers**

[![Hackathon](https://img.shields.io/badge/Toggle%20Wars-Track%2002%3A%20AI%20Agents%20%26%20Feature%20Flags-6668FF?style=for-the-badge)](https://flagsmith.com/)
[![Flagsmith](https://img.shields.io/badge/Flagsmith-CLI%20v2%20%2B%20Local--Eval%20SDK-2EE59D?style=for-the-badge)](https://docs.flagsmith.com/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Inference%20Router-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)

*Human-in-the-loop approvals for every traffic promotion. Zero-delay autonomous rollback the moment canary errors breach 5%.*

</div>

---

## Why CanaryGuard?

Shipping a new AI router or model behind a feature flag reduces blast radius, **but teams are still vulnerable** when a silent regression hits production and on-call engineers have to notice the spike and manually revert traffic weights.

**CanaryGuard** pairs **Flagsmith CLI v2** and **Flagsmith's Python Server-Side SDK in local-evaluation mode** (`3s` refresh) with an autonomous release-engineering agent (`agent.py`):

- **Safe Promotions (Human-Gated):** Evaluates live latency & error telemetry, outputs a structured JSON risk assessment, and **pauses at `[HUMAN APPROVAL GATE]`** until the operator enters `y` for each `10% → 25% → 50% → 100%` stage.
- **Autonomous Kill-Switch (Zero Human Delay):** Continuously monitors `v2_canary` over 3-second windows. As soon as `canary_requests >= 5` and `error_rate > 5.0%`, CanaryGuard immediately runs `flagsmith --yes flag update inference_router --weight 38318=0`, restores `100%` of traffic to `v1_stable`, and prints a structured JSON post-mortem.

---

## Screenshots (Live End-to-End Demo)

### 1. Flagsmith Local-Eval Architecture & Baseline Traffic
![CanaryGuard Architecture](docs/screenshots/01-architecture.png)

### 2. Human Approval Gate & `0% → 10%` Safe Promotion (`75.6ms → 20.1ms`)
![Human Approval Gate and 10% Promotion](docs/screenshots/02-approval-promotion.png)

### 3. Fault Injection at `25%` & Autonomous Kill-Switch Rollback (`25% → 0%`)
![Autonomous Kill-Switch Rollback](docs/screenshots/03-autonomous-killswitch.png)

### 4. Production Protected (`v2_canary: 0% · v1_stable: 100%`)
![CanaryGuard Summary](docs/screenshots/04-protected-summary.png)

---

## Architecture

```mermaid
flowchart LR
    T["traffic.py<br/>Continuous User Requests"] -->|POST /infer/user_id| A["app.py<br/>FastAPI Router"]
    F["Flagsmith Production<br/>inference_router (ID: 307644)"] -->|Local-Eval SDK<br/>3s refresh| A
    A -->|GET /metrics<br/>POST /metrics/reset| G["agent.py<br/>CanaryGuard Agent"]
    G -->|Human 'y' Gate:<br/>10% -> 25% -> 50% -> 100%| CLI["Flagsmith CLI v2<br/>flag update --weight 38318=W"]
    G -->|CRITICAL ALERT:<br/>err > 5% & reqs >= 5| KS["Autonomous Kill-Switch<br/>--weight 38318=0 + Post-Mortem"]
    CLI --> F
    KS --> F
```

### Repository Layout

| File | Role |
|---|---|
| [`app.py`](app.py) | FastAPI inference router (`POST /infer/{user_id}`, `GET /metrics`, `POST /metrics/reset`, `POST /simulate-fault/{enabled}`) using Flagsmith local evaluation (`environment_refresh_interval_seconds=3`). |
| [`agent.py`](agent.py) | Autonomous rollout & kill-switch agent: inspects telemetry, prints JSON risk assessments, pauses for `y/n` approval at `10% → 25% → 50% → 100%`, and auto-executes `38318=0` rollback on breach. |
| [`traffic.py`](traffic.py) | Live traffic generator sending continuous per-user inference requests and streaming variant, latency (`ms`), and `OK`/`ERROR` status. |
| [`flagsmith.json`](flagsmith.json) | Flagsmith CLI v2 project/environment binding (`project: 56838`, `environment: V9prRqmSMyacbowk6SW2uQ`). |
| [`SKILL.md`](SKILL.md) | Reusable agent skill (`canaryguard-flagsmith-rollout`) codifying the inspect, gated rollout, and autonomous kill-switch workflow. |

---

## Verified Live Demo Telemetry

Measured during our end-to-end live run against Flagsmith (`CanaryGuard-Demo`, `inference_router`):

| Stage | Weight (`v2_canary`) | `v1_stable` Avg Latency | `v2_canary` Avg Latency | Canary Error Rate | Agent Action |
|---|---:|---:|---:|---:|---|
| **Baseline** | `0%` | `74.4 ms` | `—` | `0.0%` | Risk assessment → `[HUMAN APPROVAL GATE]` |
| **Part A (Safe Promotion)** | `10%` | `75.6 ms` | **`20.1 ms`** (`-55.5 ms`) | **`0.0%`** | Recommendation: `"promote"` (`>70%` faster) |
| **Part B (Fault Injected)** | `25%` | `76.0 ms` | `20.8 ms` | **`20.0%`** (`5` reqs) | `[CRITICAL ALERT]` → **Autonomous `38318=0` rollback** |

<details>
<summary>Sample captured agent.py post-mortem output from the live fault-injection run</summary>

```json
[CRITICAL ALERT] Canary error rate reached 20.0% with 5 requests (threshold: 5.0%).
[CanaryGuard] Executing autonomous kill-switch rollback to 0% canary...
[Flagsmith CLI] Updated 'inference_router' -> v2_canary=0%, v1_stable=100%
[CanaryGuard post-mortem]
{
  "incident": "Canary error rate reached 20.0% with 5 requests (threshold: 5.0%).",
  "action": "set v2_canary weight to 0%",
  "metrics": {
    "v1_stable": { "requests": 39, "error_rate": 0.0, "avg_latency_ms": 76.0 },
    "v2_canary": { "requests": 5, "error_rate": 20.0, "avg_latency_ms": 20.8 }
  }
}
[CanaryGuard] Rollback complete. Production traffic restored to v1_stable.
```

</details>

---

## Flagsmith Configuration

- **Flagsmith Project:** `CanaryGuard-Demo` (ID: `56838`)
- **Environment:** `Production` (ID: `V9prRqmSMyacbowk6SW2uQ`, configured in [`flagsmith.json`](flagsmith.json))
- **Multivariate Feature Flag:** `inference_router` (Feature ID: `307644`)
  - **Control / Default:** `"v1_stable"` (~`75 ms` simulated latency)
  - **Canary Variant:** `"v2_canary"` (Variant ID: `38318`, ~`20 ms` simulated latency)

---

## Quickstart (PowerShell)

### 1. Prerequisites & Pre-Flight Reset

```powershell
python -m pip install fastapi uvicorn flagsmith requests
flagsmith --yes flag update inference_router --weight 38318=0
flagsmith flag get inference_router --json --jq '{feature,enabled,value,variants}'
```

Set `FLAGSMITH_ENVIRONMENT_KEY` to your **Production server-side SDK key** (required for Flagsmith local evaluation; never commit keys to source control).

### 2. Run the 4-Terminal Live Demo

Open four PowerShell terminals inside `D:\wemake\canaryguard`:

1. **Terminal 1 — FastAPI Inference Router + Flagsmith Local-Eval SDK:**
   ```powershell
   $env:FLAGSMITH_ENVIRONMENT_KEY = "<PRODUCTION_ENVIRONMENT_SDK_KEY>"
   python -m uvicorn app:app --host 127.0.0.1 --port 8000
   ```
2. **Terminal 2 — Live User Traffic Simulator:**
   ```powershell
   python traffic.py
   ```
3. **Terminal 3 — CanaryGuard Rollout & Kill-Switch Agent:**
   ```powershell
   python agent.py
   ```
   Enter `y` at the `10%` gate to watch latency drop from `~75 ms` to `~20 ms`, then enter `y` at the `25%` gate.
4. **Terminal 4 — Inject Canary Regression Fault:**
   ```powershell
   Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/simulate-fault/true"
   ```
   `agent.py` detects the `> 5.0%` error rate once `>= 5` canary requests arrive, autonomously executes `flagsmith --yes flag update inference_router --weight 38318=0`, prints the JSON post-mortem, and restores `100%` of `traffic.py` traffic to `v1_stable`.

To reset fault injection after the demo:
```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/simulate-fault/false"
```

---

## Built-In Safety Guardrails

- **Strict Human Gate for Promotions:** No weight increase (`10% → 25% → 50% → 100%`) executes until an operator explicitly enters `y`.
- **Zero-Approval Emergency Kill-Switch:** When `canary["requests"] >= 5` and `canary["error_rate"] > 5.0`, `agent.py` bypasses prompts and runs `flagsmith --yes flag update inference_router --weight 38318=0` immediately.
- **Hardened CLI Subprocess Execution:** Uses `stdin=subprocess.DEVNULL`, `encoding="utf-8"` with `errors="replace"`, and a `15s` timeout so interactive prompts or console encoding issues on Windows cannot hang a rollback.
#   C a n a r y G u a r d  
 
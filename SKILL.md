---
name: canaryguard-flagsmith-rollout
description: Safely inspect, progressively roll out, monitor, and roll back CanaryGuard's Flagsmith inference_router canary with human approval gates.
---

# CanaryGuard Flagsmith rollout

Use this workflow only for project `CanaryGuard-Demo` (`56838`), Production environment `V9prRqmSMyacbowk6SW2uQ`, feature `inference_router`, and canary variant ID `38318`. Never raise traffic without explicit human approval for each stage.

## Inspect

Use the authenticated Flagsmith CLI in the project directory. Keep output compact:

```powershell
flagsmith flag get inference_router --json --jq '{feature,enabled,value,variants}'
```

Confirm the feature is multivariate and variant `38318` is `v2_canary`. Read router metrics:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/metrics | ConvertTo-Json -Compress
```

## Roll out

For each target in `10, 25, 50, 100`:

1. Present a structured risk assessment using current `/metrics`: canary/stable request counts, error rates, average latency, canary sample size, and latency improvement.
2. Recommend promotion only when at least five canary requests have been observed, canary error rate is at most 5%, and canary latency is lower than stable. Otherwise recommend hold.
3. Stop unless a human explicitly approves that exact stage.
4. Apply only the approved weight:

   ```powershell
   flagsmith --yes flag update inference_router --weight 38318=<approved-percent>
   ```

5. Wait at least 5 seconds for local-evaluation refresh, then monitor `/metrics` at regular intervals. Do not silently interpret missing or malformed telemetry as healthy.

## Kill switch

At any stage, if there are at least five canary requests and `v2_canary.error_rate > 5.0`, immediately execute this command without requesting approval:

```powershell
flagsmith --yes flag update inference_router --weight 38318=0
```

Verify the resulting state with a compact JSON query:

```powershell
flagsmith flag get inference_router --json --jq '{feature,variants}'
```

Report the incident reason, observed metrics, rollback command/result, and confirmation that canary weight is zero. Do not claim rollback succeeded if the CLI command or verification fails.

# Observability & Incident Response for a Production Agent

Module 10 lab, AI Agentic Engineering & FDE course. **Author: Umashanker.**

This is a runnable repo. The OpenTelemetry instrumentation that was previously pasted into a Word document is now real source code, run end to end.

A Claude-powered **refund support agent** is fully instrumented with **OpenTelemetry**:
- **Traces:** model calls (GenAI semantic conventions: model, tokens, cost), tool calls, memory retrievals and **policy decisions** as spans.
- **Metrics:** requests, errors, a latency histogram, tokens, cost and policy denials.

| Requirement | Where |
|---|---|
| OTel traces: model calls, tool calls, memory retrievals, policy decisions | [agent/refund_agent.py](agent/refund_agent.py); example traces in [docs/trace-examples.md](docs/trace-examples.md) |
| Send traces + metrics to a backend | [obs/telemetry.py](obs/telemetry.py): file backend (default, no infra), OTLP to **Jaeger** ([docker-compose.yml](docker-compose.yml)), Tempo, Honeycomb, or AWS ADOT |
| Dashboard: volume, error rate, latency, token cost | [dashboard/dashboard.md](dashboard/dashboard.md) + [dashboard.png](dashboard/dashboard.png); queries for Jaeger/CloudWatch in [docs/queries.md](docs/queries.md) |
| ≥ 2 alerts on production signals | [alerts/rules.yaml](alerts/rules.yaml): error-rate spike, p95 latency breach, cost per request, policy-denial collapse (regression detector) |
| Incident-response runbook (false positive + regressed behaviour) | [docs/runbook.md](docs/runbook.md) |
| Pre-deployment regression check | [evalcheck/predeploy.py](evalcheck/predeploy.py): asserts on traces, exit 1 blocks deploy |

![dashboard](dashboard/dashboard.png)

## Setup
```bash
pip install -r requirements.txt
cp .env.example .env                    # ANTHROPIC_API_KEY (+ optional ANTHROPIC_BASE_URL)
python run_traffic.py --count 12 --fresh
python -m dashboard.build               # view KPIs: dashboard/dashboard.md (+ dashboard.png)
```

**Viewing traces in Jaeger:**
1. Run `docker compose up -d`.
2. Run `OTEL_BACKEND=both OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318 python run_traffic.py`.
3. Open http://localhost:16686 and select service `refund-agent`.

## Trigger a sample alert
```bash
FAULT_LATENCY_S=5 FAULT_TOOL_ERROR_RATE=0.5 python run_traffic.py --count 6   # slow model + failing tool
python -m alerts.check                                                       # error_rate_spike + latency_p95_breach FIRE (exit 2)
```
Recorded outputs: [alerts/sample_ok.txt](alerts/sample_ok.txt) (all green) and [alerts/sample_firing.txt](alerts/sample_firing.txt). In the firing run, error rate was 27.8% and p95 was 13.1 s; both alerts fired and were written to `alerts/alerts.log`.

## Pre-deploy regression check
```bash
python -m evalcheck.predeploy                            # PASS: evalcheck/sample_pass.txt
FAULT_POLICY_REGRESSION=1 python -m evalcheck.predeploy  # FAIL, deploy blocked: evalcheck/sample_fail_policy_regression.txt
```
The check runs fixed cases and asserts on **traces**: `get_order` comes before `issue_refund`, there's a policy span for every refund, and the outcomes match policy. With the injected policy regression, the out-of-policy orders A101 and A103 were refunded, so the check failed and blocked the deploy.

`telemetry/` contains the sample spans and metrics from the recorded run (fictional orders). No credentials are committed.

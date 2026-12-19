# Dashboard and alert queries

The lab's default backend is the OTel **file exporter** (`telemetry/spans.jsonl`), queried by `dashboard/metrics.py`. The same signals can be sent with `OTEL_BACKEND=otlp` to Jaeger (docker-compose.yml), Grafana Tempo/Prometheus, Honeycomb, or AWS (ADOT collector → X-Ray + CloudWatch). Here are the equivalent queries:

| Panel / alert | File backend (this repo) | Jaeger UI | CloudWatch Logs Insights (spans via ADOT/Transaction Search) |
|---|---|---|---|
| Request volume | `count(name == "agent.request")` per minute | Service `refund-agent`, operation `agent.request` | `filter name = "agent.request" \| stats count(*) by bin(1m)` |
| Error rate | errors / requests on `agent.request` | Tags: `error=true` | `filter name="agent.request" \| stats sum(status.code="ERROR")/count(*) by bin(5m)` |
| Latency p50/p95 | percentiles of `duration_ms` | Trace duration histogram | `stats pct(durationNano, 95) by bin(5m)` |
| Token cost | sum of `cost_usd` on `gen_ai.chat*` spans | Tag `cost_usd` | `filter name like "gen_ai.chat" \| stats sum(attributes.cost_usd) by bin(1h)` |
| Policy denials | count of `policy.decision` with `policy.decision=deny` | Tag `policy.decision=deny` | `filter name="policy.decision" \| stats count(*) by attributes.policy.decision` |

OTel metrics (`agent.requests`, `agent.errors`, `agent.latency_ms`, `gen_ai.tokens`, `gen_ai.cost_usd`, `policy.denials`) are exported in parallel (`telemetry/metrics.jsonl`, or OTLP), for Prometheus-style dashboards and alerting.

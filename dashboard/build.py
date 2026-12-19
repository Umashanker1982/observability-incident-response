"""Builds the dashboard: dashboard/dashboard.md (KPIs) + dashboard/dashboard.png (volume, error rate, latency, token cost over time)."""
import datetime, pathlib
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from dashboard.metrics import load, summarize, by_minute, pct

OUT = pathlib.Path(__file__).resolve().parent
spans = load(); s = summarize(spans); rows = by_minute(spans)
t = [datetime.datetime.fromtimestamp(k).strftime("%H:%M") for k in rows]
fig, ax = plt.subplots(2, 2, figsize=(12, 6.5)); fig.suptitle("refund-agent: production dashboard (OpenTelemetry)", fontsize=13)
ax[0][0].bar(t, [r["requests"] for r in rows.values()], color="#3b82f6"); ax[0][0].set_title("Request volume / min")
ax[0][1].plot(t, [100 * r["errors"] / r["requests"] for r in rows.values()], "o-", color="#dc2626"); ax[0][1].axhline(10, ls="--", c="gray"); ax[0][1].set_title("Error rate % (alert > 10%)")
ax[1][0].plot(t, [pct(r["lat"], 50) / 1000 for r in rows.values()], "o-", label="p50"); ax[1][0].plot(t, [pct(r["lat"], 95) / 1000 for r in rows.values()], "o-", label="p95")
ax[1][0].axhline(10, ls="--", c="gray"); ax[1][0].set_title("Latency s (alert p95 > 10 s)"); ax[1][0].legend()
ax[1][1].bar(t, [r["cost"] * 1000 for r in rows.values()], color="#059669"); ax[1][1].set_title("Token cost per min (USD × 1000)")
for a in ax.flat:
    a.tick_params(axis="x", labelsize=8, rotation=45); a.grid(alpha=.3)
plt.tight_layout(); plt.savefig(OUT / "dashboard.png", dpi=110)
md = ["# Dashboard: refund-agent", "", f"Window: all spans in telemetry/spans.jsonl · generated {datetime.datetime.now():%Y-%m-%d %H:%M}", "", "![dashboard](dashboard.png)", "",
      "| KPI | Value |", "|---|---|", f"| Requests | {s['requests']} |", f"| Error rate | {s['error_rate']:.1%} ({s['errors']}) |",
      f"| Latency p50 / p95 | {s['latency_p50_ms']/1000:.1f} s / {s['latency_p95_ms']/1000:.1f} s |", f"| LLM calls | {s['llm_calls']} |",
      f"| Tokens in / out | {s['tokens_in']:,} / {s['tokens_out']:,} |", f"| Token cost | ${s['cost_usd']:.4f} (${s['cost_per_request']:.5f}/request) |",
      f"| Tool calls / errors | {s['tool_calls']} / {s['tool_errors']} |", f"| Policy decisions / denials | {s['policy_decisions']} / {s['policy_denials']} |",
      f"| Outcomes | {s['outcomes']} |"]
(OUT / "dashboard.md").write_text("\n".join(md) + "\n"); print("\n".join(md[6:]))

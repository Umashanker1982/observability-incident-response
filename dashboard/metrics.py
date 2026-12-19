"""Queries over the span store (the 'file' backend). Equivalent queries for Jaeger/Tempo/CloudWatch are in docs/queries.md."""
import json, statistics
from collections import defaultdict
from pathlib import Path
SPANS = Path(__file__).resolve().parent.parent / "telemetry" / "spans.jsonl"


def load(path=SPANS):
    return [json.loads(l) for l in open(path)] if path.exists() else []


def pct(xs, p):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))] if xs else 0


def summarize(spans, since=None):
    roots = [s for s in spans if s["name"] == "agent.request" and (since is None or s["start"] >= since)]
    ids = {s["trace_id"] for s in roots}
    llm = [s for s in spans if s["name"].startswith("gen_ai.chat") and s["trace_id"] in ids]
    pol = [s for s in spans if s["name"] == "policy.decision" and s["trace_id"] in ids]
    tools = [s for s in spans if s["name"].startswith("tool.") and s["trace_id"] in ids]
    lat = [s["duration_ms"] for s in roots]
    errs = [s for s in roots if s["status"] == "ERROR"]
    cost = sum(s["attributes"].get("cost_usd", 0) for s in llm)
    outcomes = defaultdict(int)
    for s in roots:
        outcomes[s["attributes"].get("agent.outcome", "?")] += 1
    return {"requests": len(roots), "errors": len(errs), "error_rate": len(errs) / len(roots) if roots else 0,
            "latency_p50_ms": pct(lat, 50), "latency_p95_ms": pct(lat, 95),
            "tokens_in": sum(s["attributes"].get("gen_ai.usage.input_tokens", 0) for s in llm),
            "tokens_out": sum(s["attributes"].get("gen_ai.usage.output_tokens", 0) for s in llm),
            "cost_usd": cost, "cost_per_request": cost / len(roots) if roots else 0, "llm_calls": len(llm),
            "tool_calls": len(tools), "tool_errors": sum(1 for s in tools if s["status"] == "ERROR"),
            "policy_decisions": len(pol), "policy_denials": sum(1 for s in pol if s["attributes"].get("policy.decision") == "deny"),
            "outcomes": dict(outcomes)}


def by_minute(spans):
    rows = defaultdict(lambda: {"requests": 0, "errors": 0, "lat": [], "cost": 0.0})
    tid2min = {}
    for s in spans:
        if s["name"] == "agent.request":
            m = int(s["start"] // 60) * 60; tid2min[s["trace_id"]] = m
            r = rows[m]; r["requests"] += 1; r["errors"] += s["status"] == "ERROR"; r["lat"].append(s["duration_ms"])
    for s in spans:
        if s["name"].startswith("gen_ai.chat") and s["trace_id"] in tid2min:
            rows[tid2min[s["trace_id"]]]["cost"] += s["attributes"].get("cost_usd", 0)
    return dict(sorted(rows.items()))

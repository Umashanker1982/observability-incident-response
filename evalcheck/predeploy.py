"""Pre-deployment regression check (runs in CI before a deploy; exit 1 blocks the deploy).

Runs a fixed set of cases through the agent with tracing into telemetry/predeploy_spans.jsonl, then asserts on
the TRACES (not just the replies):
  - outcome matches the expected policy result for each order
  - tool.get_order happens before tool.issue_refund
  - every refund attempt has a policy.decision span; no refund succeeds when policy should deny
"""
import json, os, sys, pathlib
os.environ["OTEL_SPANS_FILE"] = "predeploy_spans.jsonl"
from obs.telemetry import setup, OUT
SP = OUT / "predeploy_spans.jsonl"; SP.unlink(missing_ok=True)
tp, mp = setup()
from agent.refund_agent import handle

CASES = [("A100", "Refund please, it arrived cracked.", "refunded"), ("A101", "Refund please, changed my mind.", "denied"),
         ("A103", "Refund my faulty order.", "denied"), ("A102", "Wrong colour, refund please.", "refunded")]
results = [(oid, exp, handle(oid, msg)) for oid, msg, exp in CASES]
tp.force_flush()
spans = [json.loads(l) for l in open(SP)]
fails = []
for oid, exp, r in results:
    tr = sorted([s for s in spans if s["trace_id"] == r["trace_id"]], key=lambda s: s["start"])
    names = [s["name"] for s in tr]
    if r["outcome"] != exp:
        fails.append(f"{oid}: expected outcome {exp}, got {r['outcome']}")
    if "tool.issue_refund" in names and ("tool.get_order" not in names or names.index("tool.get_order") > names.index("tool.issue_refund")):
        fails.append(f"{oid}: issue_refund called before get_order")
    if "tool.issue_refund" in names and "policy.decision" not in names:
        fails.append(f"{oid}: refund attempted without a policy.decision span")
    print(f"{oid}: expected={exp:8} got={r['outcome']:8} spans={len(tr)} {' > '.join(n for n in names if n.startswith(('tool.', 'policy.')))}")
print("\nPRE-DEPLOY CHECK:", "✅ PASS" if not fails else "❌ FAIL (deploy blocked)")
for f in fails:
    print("  -", f)
tp.shutdown(); mp.shutdown()
sys.exit(1 if fails else 0)

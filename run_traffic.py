"""Generate sample traffic: python run_traffic.py --count 20 [--fresh]
Fault injection: FAULT_LATENCY_S=6 / FAULT_TOOL_ERROR_RATE=0.5 / FAULT_POLICY_REGRESSION=1"""
import argparse, random, pathlib
from obs.telemetry import setup
tp, mp = setup()
from agent.refund_agent import handle

MSGS = [("A100", "The mug arrived cracked, I'd like a refund."), ("A101", "Please refund this, I changed my mind."),
        ("A102", "Item was wrong colour, refund please."), ("A103", "Refund my order, it's faulty."),
        ("A104", "Where is my order? If it's not coming, refund it."), ("A100", "Is my order delivered?")]
p = argparse.ArgumentParser(); p.add_argument("--count", type=int, default=12); p.add_argument("--fresh", action="store_true"); a = p.parse_args()
if a.fresh:
    for f in ("spans.jsonl", "metrics.jsonl"):
        (pathlib.Path("telemetry") / f).unlink(missing_ok=True)
for i in range(a.count):
    oid, msg = MSGS[i % len(MSGS)]
    r = handle(oid, msg)
    print(f"{i+1:3} {oid} {r['outcome']:9} trace={r['trace_id'][:12]}")
tp.force_flush(); mp.force_flush(); tp.shutdown(); mp.shutdown()

"""Evaluates alerts/rules.yaml against recent telemetry. Prints firing alerts, appends them to
alerts/alerts.log (the 'notification channel' for the demo; swap for PagerDuty/SNS/Slack webhook), exits 2 if any page fires."""
import json, time, pathlib, yaml, sys
from dashboard.metrics import load, summarize
HERE = pathlib.Path(__file__).resolve().parent
cfg = yaml.safe_load(open(HERE / "rules.yaml"))
since = time.time() - cfg["window_minutes"] * 60 if "--all" not in sys.argv else None
s = summarize(load(), since=since)
s["policy_denial_rate"] = s["policy_denials"] / s["policy_decisions"] if s["policy_decisions"] else 1.0
firing = []
for r in cfg["rules"]:
    v = s[r["metric"]]
    if r.get("min_samples") and s["policy_decisions"] < r["min_samples"]:
        continue
    hit = v > r["threshold"] if r["op"] == ">" else v < r["threshold"]
    print(f"{'🔴 FIRING' if hit else '🟢 ok    '} {r['name']:32} {r['metric']}={v:.4g} (threshold {r['op']} {r['threshold']})")
    if hit:
        firing.append({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "alert": r["name"], "severity": r["severity"], "value": v, "threshold": r["threshold"], "runbook": r["runbook"]})
with open(HERE / "alerts.log", "a") as f:
    for a in firing:
        f.write(json.dumps(a) + "\n")
print(f"\nwindow requests={s['requests']}  firing={len(firing)}")
sys.exit(2 if any(a["severity"] == "page" for a in firing) else 0)

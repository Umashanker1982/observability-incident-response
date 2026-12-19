# Incident response runbook: refund-agent

**Scope:** production incidents where the refund agent behaves wrongly. That includes *regressed behaviour* (false approvals or wrong denials) and *false-positive alerts*.
**On-call:** the platform engineer on rotation (PagerDuty `refund-agent`). **Escalation:** agent owner, then the Support Ops lead. Finance is involved if money moved.

## Alerts and first response

| Alert | Trigger (alerts/rules.yaml) | First 10 minutes |
|---|---|---|
| <a id="a1-error-rate-spike"></a>**A1 error_rate_spike** | Error rate > 10% (15 min) | Open the dashboard and filter `agent.request` with status ERROR. Look at the `exception` events on the failing child span: tool timeout, or a model/provider 5xx? If a tool is failing, check the orders service health and enable the "human handoff" fallback |
| <a id="a2-latency-p95-breach"></a>**A2 latency_p95_breach** | p95 > 10 s | Compare the `gen_ai.chat` span durations with `anthropic.messages.create`. If the model call itself is slow, it's the provider (check the status page and switch to the fallback model). If our own span is slow, look at retries or loops (count of `gen_ai.chat` spans per trace) |
| <a id="a3-cost-threshold"></a>**A3 cost_per_request_high** | > $0.002 per request | Find traces with the most `gen_ai.chat` spans or tokens. Usual causes: tool-call loops, a prompt-size regression, or a model switched to a pricier tier |
| <a id="a4-policy-regression-false-approvals"></a>**A4 policy_denials_dropped_to_zero** | Denial rate < 5% over ≥ 6 policy decisions | **Possible false approvals; treat as SEV-2 (money moving).** See the procedure below |

## Procedure: regressed agent behaviour (e.g. false refund approvals)
1. **Confirm (≤ 10 min).** Query `policy.decision` spans in the alert window. Are `policy.failed_rules` empty on orders that should fail (over 30 days, over $200)? Pull 3 example traces.
2. **Contain (≤ 15 min).** Turn on the `refunds_require_human` feature flag, so `issue_refund` queues for human approval instead of executing. The agent keeps answering questions.
3. **Find the change.** Compare `agent.version` and `service.version` on the failing traces with the last good window. Check the deploy log, prompt or config commits, policy-engine releases and model version.
4. **Roll back.** Redeploy the last version that passed `evalcheck/predeploy.py`. Verify with a fresh predeploy run (it must PASS) and with live denial rate back at baseline (about 30–50%).
5. **Remediate.** Export the list of refunds approved while affected (trace IDs plus order IDs). Finance reviews and reverses where needed. Notify affected customers if required.
6. **Prevent.** Add the failing orders as new cases in `evalcheck/predeploy.py`, write the postmortem within 5 business days, and tune the alert if detection was slow.

## Procedure: false-positive alert
1. **Validate the signal.** Check sample size (alerts with few requests are noisy; A4 needs at least 6 decisions). Was the window dominated by a test or synthetic run? Look at `deployment.environment`.
2. **If false positive:** acknowledge, annotate the incident with the reason, and **don't** silence the alert without a ticket.
3. **Fix the rule.** Adjust the threshold, minimum samples or window in `alerts/rules.yaml`. Replay the recorded telemetry with `python -m alerts.check --all` to confirm it no longer fires on that data, but still fires on the fault-injection data.
4. **Record it.** Track the alert's precision (true pages / total pages) monthly. Below 70% triggers a rule review.

## Useful commands
```bash
python -m dashboard.build                 # refresh KPIs + charts
python -m alerts.check                    # evaluate alert rules now
python -m evalcheck.predeploy             # must PASS before any deploy / rollback target
```

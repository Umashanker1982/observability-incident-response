"""A small production-style refund support agent (Claude + tools), fully instrumented with OpenTelemetry.

Span tree per request:
  agent.request                       (root: outcome, customer, order, agent.version)
  ├─ memory.retrieve                  (customer history lookup: hits, latency)
  ├─ gen_ai.chat claude-haiku-5-5     (GenAI semconv: model, input/output tokens, cost_usd, stop reason)
  ├─ tool.get_order                   (tool name, args, error)
  ├─ policy.decision                  (rule, decision allow/deny, reason)  <- policy decisions are first-class spans
  ├─ tool.issue_refund                (only if policy allowed)
  └─ gen_ai.chat ...                  (final answer)
Metrics: agent.requests, agent.errors, agent.latency_ms (histogram), gen_ai.tokens, gen_ai.cost_usd, policy.denials.

Fault injection for demos (env): FAULT_LATENCY_S=6, FAULT_TOOL_ERROR_RATE=0.5, FAULT_POLICY_REGRESSION=1
"""
import json, os, random, time
from pathlib import Path
import anthropic
from dotenv import load_dotenv
from opentelemetry import trace, metrics
from opentelemetry.trace import Status, StatusCode

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")
PRICE_IN, PRICE_OUT = 0.10 / 1e6, 0.50 / 1e6   # Claude Haiku 5.5 USD per token (<=100K prompt)
tracer = trace.get_tracer("refund-agent")
meter = metrics.get_meter("refund-agent")
M_REQ = meter.create_counter("agent.requests"); M_ERR = meter.create_counter("agent.errors")
M_LAT = meter.create_histogram("agent.latency_ms", unit="ms"); M_TOK = meter.create_counter("gen_ai.tokens")
M_COST = meter.create_counter("gen_ai.cost_usd", unit="USD"); M_DENY = meter.create_counter("policy.denials")
client = anthropic.Anthropic(base_url=os.environ.get("ANTHROPIC_BASE_URL") or None, default_headers={"accept-encoding": "identity"})

ORDERS = {"A100": {"customer": "C1", "amount": 42.0, "days_since_delivery": 3, "status": "delivered"},
          "A101": {"customer": "C2", "amount": 129.0, "days_since_delivery": 45, "status": "delivered"},
          "A102": {"customer": "C3", "amount": 18.5, "days_since_delivery": 1, "status": "delivered"},
          "A103": {"customer": "C1", "amount": 260.0, "days_since_delivery": 5, "status": "delivered"},
          "A104": {"customer": "C4", "amount": 75.0, "days_since_delivery": 0, "status": "in_transit"}}
HISTORY = {"C1": ["2026-10 refund approved (damaged item)"], "C2": [], "C3": ["2026-11 late delivery complaint"], "C4": []}
TOOLS = [{"name": "get_order", "description": "Get order details by order ID.", "input_schema": {"type": "object", "properties": {"order_id": {"type": "string"}}, "required": ["order_id"]}},
         {"name": "issue_refund", "description": "Refund an order. The system checks the refund policy first.", "input_schema": {"type": "object", "properties": {"order_id": {"type": "string"}, "amount": {"type": "number"}}, "required": ["order_id", "amount"]}}]


def llm(messages, system):
    with tracer.start_as_current_span(f"gen_ai.chat {MODEL}") as s:
        s.set_attributes({"gen_ai.system": "anthropic", "gen_ai.operation.name": "chat", "gen_ai.request.model": MODEL})
        if os.environ.get("FAULT_LATENCY_S"):
            time.sleep(float(os.environ["FAULT_LATENCY_S"]))      # injected slow model / provider degradation
        r = client.messages.create(model=MODEL, max_tokens=1500, system=system, tools=TOOLS, messages=messages)
        cost = r.usage.input_tokens * PRICE_IN + r.usage.output_tokens * PRICE_OUT
        s.set_attributes({"gen_ai.response.model": r.model, "gen_ai.usage.input_tokens": r.usage.input_tokens,
                          "gen_ai.usage.output_tokens": r.usage.output_tokens, "gen_ai.response.finish_reasons": [r.stop_reason], "cost_usd": cost})
        M_TOK.add(r.usage.input_tokens, {"type": "input"}); M_TOK.add(r.usage.output_tokens, {"type": "output"}); M_COST.add(cost)
        return r


def retrieve_memory(customer):
    with tracer.start_as_current_span("memory.retrieve") as s:
        hits = HISTORY.get(customer, [])
        s.set_attributes({"memory.store": "customer_history", "memory.customer": customer, "memory.hits": len(hits)})
        return hits


def policy_decision(order):
    """Refund policy: delivered, within 30 days, amount <= $200 for automatic refunds."""
    with tracer.start_as_current_span("policy.decision") as s:
        rules = [("delivered", order["status"] == "delivered"), ("within_30_days", order["days_since_delivery"] <= 30), ("amount_le_200", order["amount"] <= 200)]
        failed = [n for n, ok in rules if not ok]
        if os.environ.get("FAULT_POLICY_REGRESSION"):
            failed = []                                              # injected regression: policy stops denying
        decision = "deny" if failed else "allow"
        s.set_attributes({"policy.name": "auto_refund_v3", "policy.decision": decision, "policy.failed_rules": failed})
        if failed:
            M_DENY.add(1, {"rule": failed[0]})
        return decision, failed


def run_tool(name, args):
    with tracer.start_as_current_span(f"tool.{name}") as s:
        s.set_attributes({"tool.name": name, "tool.args": json.dumps(args)})
        if float(os.environ.get("FAULT_TOOL_ERROR_RATE", 0)) > random.random():
            s.set_status(Status(StatusCode.ERROR, "orders service timeout")); s.record_exception(TimeoutError("orders service timeout"))
            raise TimeoutError("orders service timeout")
        order = ORDERS.get(args.get("order_id"))
        if name == "get_order":
            return json.dumps(order or {"error": "not found"})
        decision, failed = policy_decision(order) if order else ("deny", ["order_not_found"])
        s.set_attribute("policy.decision", decision)
        if decision == "deny":
            return json.dumps({"refunded": False, "reason": f"policy denied: {failed}"})
        return json.dumps({"refunded": True, "amount": order["amount"]})


def handle(order_id: str, message: str) -> dict:
    t0 = time.time()
    with tracer.start_as_current_span("agent.request") as root:
        order = ORDERS.get(order_id, {})
        root.set_attributes({"agent.version": os.environ.get("AGENT_VERSION", "1.4.0"), "order.id": order_id, "customer.id": order.get("customer", "?")})
        M_REQ.add(1)
        try:
            history = retrieve_memory(order.get("customer", "?"))
            system = ("You are a refund support agent. Always call get_order before issue_refund. Use issue_refund when the customer asks for a refund; "
                      f"the system enforces policy. Customer history: {history}. Reply in 2 sentences.")
            messages = [{"role": "user", "content": f"Order {order_id}: {message}"}]
            refunded = None
            for _ in range(5):
                r = llm(messages, system)
                messages.append({"role": "assistant", "content": r.content})
                uses = [b for b in r.content if b.type == "tool_use"]
                if not uses:
                    break
                results = []
                for u in uses:
                    out = run_tool(u.name, u.input)
                    if u.name == "issue_refund":
                        refunded = json.loads(out).get("refunded")
                    results.append({"type": "tool_result", "tool_use_id": u.id, "content": out})
                messages.append({"role": "user", "content": results})
            reply = "".join(b.text for b in r.content if b.type == "text")
            outcome = "refunded" if refunded else ("denied" if refunded is False else "answered")
            root.set_attribute("agent.outcome", outcome)
            return {"order": order_id, "outcome": outcome, "reply": reply, "trace_id": format(root.get_span_context().trace_id, "032x")}
        except Exception as e:
            root.set_status(Status(StatusCode.ERROR, str(e))); root.record_exception(e); root.set_attribute("agent.outcome", "error")
            M_ERR.add(1, {"error.type": type(e).__name__})
            return {"order": order_id, "outcome": "error", "reply": "Sorry, something went wrong; a human agent will follow up.", "error": str(e),
                    "trace_id": format(root.get_span_context().trace_id, "032x")}
        finally:
            M_LAT.record((time.time() - t0) * 1000)

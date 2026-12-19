# Example traces (from telemetry/spans.jsonl)

## Policy denial (normal request)
```
└─ agent.request [3735 ms]  agent.outcome=denied
  └─ memory.retrieve [0 ms]  memory.hits=0
  └─ gen_ai.chat claude-haiku-5-5 [1249 ms]  gen_ai.usage.input_tokens=554 gen_ai.usage.output_tokens=82 cost_usd=9.6e-05
    └─ anthropic.messages.create [1248 ms]  gen_ai.usage.input_tokens=554 gen_ai.usage.output_tokens=82
  └─ tool.get_order [0 ms]  tool.args={"order_id": "A101"}
  └─ gen_ai.chat claude-haiku-5-5 [1368 ms]  gen_ai.usage.input_tokens=680 gen_ai.usage.output_tokens=161 cost_usd=0.000148
    └─ anthropic.messages.create [1368 ms]  gen_ai.usage.input_tokens=680 gen_ai.usage.output_tokens=161
  └─ tool.issue_refund [0 ms]  tool.args={"order_id": "A101", "amount": 129.0} policy.decision=deny
    └─ policy.decision [0 ms]  policy.decision=deny policy.failed_rules=['within_30_days']
  └─ gen_ai.chat claude-haiku-5-5 [1117 ms]  gen_ai.usage.input_tokens=874 gen_ai.usage.output_tokens=77 cost_usd=0.000126
    └─ anthropic.messages.create [1117 ms]  gen_ai.usage.input_tokens=874 gen_ai.usage.output_tokens=77
```

## Error during the fault-injection run (tool timeout + slow model)
```
└─ agent.request [13063 ms] ❌ ERROR agent.outcome=error
  └─ memory.retrieve [0 ms]  memory.hits=1
  └─ gen_ai.chat claude-haiku-5-5 [6522 ms]  gen_ai.usage.input_tokens=576 gen_ai.usage.output_tokens=50 cost_usd=8.3e-05
    └─ anthropic.messages.create [1516 ms]  gen_ai.usage.input_tokens=576 gen_ai.usage.output_tokens=50
  └─ tool.get_order [0 ms]  tool.args={"order_id": "A100"}
  └─ gen_ai.chat claude-haiku-5-5 [6416 ms]  gen_ai.usage.input_tokens=670 gen_ai.usage.output_tokens=76 cost_usd=0.000105
    └─ anthropic.messages.create [1408 ms]  gen_ai.usage.input_tokens=670 gen_ai.usage.output_tokens=76
  └─ tool.issue_refund [123 ms] ❌ ERROR tool.args={"order_id": "A100", "amount": 42.0}
```

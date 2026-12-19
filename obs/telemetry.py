"""OpenTelemetry setup: traces + metrics.

Backends (choose with OTEL_BACKEND):
  file (default) - spans/metrics as JSONL in telemetry/ (the dashboard + alerts read these; works with no infra)
  otlp           - OTLP/HTTP to any collector: Jaeger, Grafana Tempo/Alloy, Honeycomb, or the AWS ADOT collector
                   (set OTEL_EXPORTER_OTLP_ENDPOINT, e.g. http://localhost:4318 for the Jaeger in docker-compose.yml)
  both           - file + otlp
"""
import json, os
from pathlib import Path
from opentelemetry import trace, metrics
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader, MetricExporter, MetricExportResult

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "telemetry"; OUT.mkdir(exist_ok=True)
RESOURCE = Resource.create({"service.name": "refund-agent", "service.version": os.environ.get("AGENT_VERSION", "1.4.0"), "deployment.environment": os.environ.get("ENV", "demo")})


class JsonlSpanExporter(SpanExporter):
    def export(self, spans):
        with (OUT / os.environ.get("OTEL_SPANS_FILE", "spans.jsonl")).open("a") as f:
            for s in spans:
                f.write(json.dumps({"trace_id": format(s.context.trace_id, "032x"), "span_id": format(s.context.span_id, "016x"),
                                    "parent_id": format(s.parent.span_id, "016x") if s.parent else None, "name": s.name,
                                    "start": s.start_time / 1e9, "end": s.end_time / 1e9, "duration_ms": (s.end_time - s.start_time) / 1e6,
                                    "status": s.status.status_code.name, "attributes": dict(s.attributes or {}),
                                    "events": [{"name": e.name, "attributes": dict(e.attributes or {})} for e in s.events]}) + "\n")
        return SpanExportResult.SUCCESS

    def shutdown(self): pass


class JsonlMetricExporter(MetricExporter):
    def __init__(self):
        super().__init__()

    def export(self, metrics_data, timeout_millis: float = 10_000, **kw):
        with (OUT / "metrics.jsonl").open("a") as f:
            f.write(metrics_data.to_json(indent=None).replace("\n", "") + "\n")
        return MetricExportResult.SUCCESS

    def force_flush(self, timeout_millis: float = 10_000) -> bool: return True
    def shutdown(self, timeout_millis: float = 30_000, **kw): pass


def setup():
    backend = os.environ.get("OTEL_BACKEND", "file")
    tp = TracerProvider(resource=RESOURCE)
    readers = []
    if backend in ("file", "both"):
        tp.add_span_processor(BatchSpanProcessor(JsonlSpanExporter()))
        readers.append(PeriodicExportingMetricReader(JsonlMetricExporter(), export_interval_millis=5000))
    if backend in ("otlp", "both"):
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        readers.append(PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=5000))
    trace.set_tracer_provider(tp)
    mp = MeterProvider(resource=RESOURCE, metric_readers=readers)
    metrics.set_meter_provider(mp)
    return tp, mp

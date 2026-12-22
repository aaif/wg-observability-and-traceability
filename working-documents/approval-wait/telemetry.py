"""Stock OpenTelemetry SDK pipelines that write what they export to JSON-lines files.

The files stand in for a backend: an independent reader sees exactly what was
exported and when (`exported_at`, wall clock in nanoseconds), nothing else.

Export configuration, as recorded in the results:
- spans: BatchSpanProcessor, SDK defaults (5 s schedule delay). A span is
  exported only after it ends, so the open turn's span is invisible until then.
- logs: SimpleLogRecordProcessor, so each event is exported when it is emitted.
"""

import json
import time
from pathlib import Path

from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import LogRecordExporter, LogRecordExportResult, SimpleLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult


def _append(path: Path, rows):
    with path.open("a") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


class JsonlSpanExporter(SpanExporter):
    def __init__(self, path: Path):
        self.path = path

    def export(self, spans):
        now = time.time_ns()
        _append(self.path, [{
            "kind": "span",
            "exported_at": now,
            "name": s.name,
            "trace_id": f"{s.context.trace_id:032x}",
            "span_id": f"{s.context.span_id:016x}",
            "parent_span_id": f"{s.parent.span_id:016x}" if s.parent else None,
            "start": s.start_time,
            "end": s.end_time,
            "attributes": dict(s.attributes or {}),
        } for s in spans])
        return SpanExportResult.SUCCESS


class JsonlLogExporter(LogRecordExporter):
    def __init__(self, path: Path):
        self.path = path

    def export(self, batch):
        now = time.time_ns()
        _append(self.path, [{
            "kind": "log",
            "exported_at": now,
            "event_name": r.log_record.event_name,
            "trace_id": f"{r.log_record.trace_id:032x}",
            "span_id": f"{r.log_record.span_id:016x}",
            "timestamp": r.log_record.timestamp,
            "observed_timestamp": r.log_record.observed_timestamp,
            "attributes": dict(r.log_record.attributes or {}),
        } for r in batch])
        return LogRecordExportResult.SUCCESS

    def shutdown(self):
        pass


def pipelines(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    resource = Resource.create({"service.name": "support-agent-fixture"})
    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(BatchSpanProcessor(JsonlSpanExporter(out / "spans.jsonl")))
    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(SimpleLogRecordProcessor(JsonlLogExporter(out / "logs.jsonl")))
    return tracer_provider, logger_provider

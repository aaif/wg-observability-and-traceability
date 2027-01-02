#!/usr/bin/env python3
"""Record the spans the MCP Python SDK exports when one tool call is retried.

A local MCP server holds the first `lookup_status` request until the client times
out, then answers the second. Nothing leaves this machine and no model is called.
The only hand-written span is `execute_tool lookup_status`, standing in for the
agent runtime. Every other span comes from the SDK's own instrumentation.

Run: python3 capture.py            print the spans for both retry layers
     python3 capture.py --check    exit 1 if they differ from expected.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import socket
import sys
from pathlib import Path

import anyio
import uvicorn
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp.shared.exceptions import MCPError
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

EXPECTED = Path(__file__).resolve().parent / "expected.json"
TIMEOUT = 0.5
SPAN = "execute_tool lookup_status"

exporter = InMemorySpanExporter()
provider = TracerProvider()
provider.add_span_processor(SimpleSpanProcessor(exporter))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("example-agent-runtime")

requests_received = 0
server = MCPServer("status")


@server.tool()
async def lookup_status(order_id: str) -> str:
    """Look up an order. Read-only."""
    global requests_received
    requests_received += 1
    if requests_received == 1:
        await anyio.sleep(TIMEOUT * 10)
    return f"{order_id}: shipped"


async def retry_in_middleware(message, call_next):
    """Retry a timed-out tool call once, inside the SDK client."""
    try:
        return await call_next(message)
    except MCPError:
        if message.method != "tools/call":
            raise
        return await call_next(message)


async def call(client: Client) -> str:
    result = await client.call_tool("lookup_status", {"order_id": "1042"},
                                    read_timeout_seconds=TIMEOUT)
    return result.content[0].text


async def capture(url: str, layer: str) -> dict:
    global requests_received
    middleware = [retry_in_middleware] if layer == "client_middleware" else None
    async with Client(url, middleware=middleware) as client:
        await client.list_tools()
        requests_received = 0
        exporter.clear()
        with tracer.start_as_current_span(SPAN):
            try:
                result = await call(client)
            except MCPError:
                if layer == "client_middleware":
                    raise
                result = await call(client)
        await anyio.sleep(TIMEOUT)
    return {"result": result, "requests_received_by_server": requests_received,
            "spans": describe(exporter.get_finished_spans())}


def describe(finished) -> list[dict]:
    """Keep what is stable between runs: names, parents, status and attributes."""
    spans = sorted((s for s in finished if "lookup_status" in s.name), key=lambda s: s.start_time)
    first = min((int(s.attributes["jsonrpc.request.id"]) for s in spans
                 if "jsonrpc.request.id" in s.attributes), default=0)
    labels = {s.context.span_id: f"s{i}" for i, s in enumerate(spans, 1)}
    out = []
    for s in spans:
        attributes = dict(s.attributes)
        if "jsonrpc.request.id" in attributes:  # renumber: the first request of the call is 1
            attributes["jsonrpc.request.id"] = str(int(attributes["jsonrpc.request.id"]) - first + 1)
        out.append({"span": labels[s.context.span_id],
                    "parent": labels.get(s.parent.span_id) if s.parent else None,
                    "name": s.name, "kind": s.kind.name, "status": s.status.status_code.name,
                    "attributes": attributes,
                    "exceptions": [e.attributes["exception.type"] for e in s.events
                                   if e.name == "exception"]})
    return out


async def run() -> dict:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    web = uvicorn.Server(uvicorn.Config(server.streamable_http_app(), host="127.0.0.1", port=port,
                                        log_level="error"))
    serving = asyncio.create_task(web.serve())
    while not web.started:
        await asyncio.sleep(0.05)
    try:
        return {layer: await capture(f"http://127.0.0.1:{port}/mcp", layer)
                for layer in ("agent_runtime", "client_middleware")}
    finally:
        web.should_exit = True
        await serving


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture one retried MCP tool call.")
    parser.add_argument("--check", action="store_true", help="compare with expected.json")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    got = asyncio.run(run())
    if not args.check:
        print(json.dumps(got, indent=2))
        return 0
    if got != json.loads(EXPECTED.read_text()):
        print("capture: the spans differ from expected.json", file=sys.stderr)
        return 1
    print("capture: the spans match expected.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())

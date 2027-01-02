# Captured evidence: a retried MCP tool call can look like one attempt

**Status:** Captured example for WG review, input to [issue #83](https://github.com/aaif/wg-observability-and-traceability/issues/83)

**Last reviewed:** 2027-01-02

The WG's gaps update lists ["Retries are not visible"](https://github.com/aaif/wg-observability-and-traceability/pull/71) as a main gap, with examples from model calls. This folder adds a runnable example for an MCP tool call, using the OpenTelemetry spans built into the MCP Python SDK.

## What it does

`capture.py` starts a local MCP server with one read-only tool, `lookup_status`. The server holds the first request until the client times out, and answers the second. The same retry is made in two places:

- **Agent runtime:** the code that called the SDK catches the timeout and calls the tool again.
- **Client middleware:** a function registered with the SDK client, `Client(middleware=[...])`, catches the timeout and sends the request again.

No model is called and nothing leaves the machine. `execute_tool lookup_status` is written by hand and stands in for the agent runtime. The SDK produces every other span.

## Result

Both runs return the same answer, and in both the server received two requests.

| What the trace shows | Retry in agent runtime | Retry in client middleware |
| --- | --- | --- |
| MCP client spans | 2 | **1** |
| Client span with an error | 1 | **0** |
| JSON-RPC IDs on client spans | both | **only the last** |
| MCP server spans | 2 | 2 |

With the retry in middleware, the client side of the trace shows one clean success. The timeout is missing. Only the server spans reveal two requests, and a client often has no access to those, for example when another organization runs the server.

This is documented behavior, not a bug found here. The SDK describes the span as covering an outgoing request, and says that [if middleware retries the request, the span describes the last attempt](https://github.com/modelcontextprotocol/python-sdk/blob/v2.4.1/src/mcp/shared/_otel.py).

It is a concrete case of a limit in the conventions: `jsonrpc.request.id` holds one value, and nothing says how a span that covers several MCP requests should report the earlier ones.

## Other differences from the conventions

These appear in the same capture, compared with the [MCP client span conventions](https://github.com/open-telemetry/semantic-conventions-genai/blob/753c589d59b8e5d3224059f5579ed4d460d3da5d/docs/mcp/registry/spans/mcp.client.md):

- The client span is named `MCP send tools/call lookup_status`. The convention is `tools/call lookup_status`, which the SDK's server span uses.
- The timed-out client span has status `ERROR` and an exception event, but no `error.type`, which the conventions require when an operation fails.
- The client spans have no `gen_ai.tool.name`, which the conventions require when the request is for a specific tool.

These are instrumentation differences in one SDK version, not gaps in the conventions.

## Run it

```sh
pip install -r requirements.txt
python3 capture.py            # print the spans
python3 capture.py --check    # compare them with expected.json
```

`expected.json` is the output from MCP Python SDK 2.4.1 and OpenTelemetry Python SDK 1.46.2 on Python 3.13, over Streamable HTTP with protocol version 2026-07-28. Request IDs are renumbered from 1. Span IDs and times are left out because they change on every run.

## Limits

- One SDK, one version and one transport. Other MCP clients may behave differently.
- The retry code is ours. The SDK does not retry a timed-out tool call by itself.
- The server span for the first request shows that the server received it, not that the tool finished.
- HTTP client spans are not captured.

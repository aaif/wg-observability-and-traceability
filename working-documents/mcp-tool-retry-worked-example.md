# Worked example: one MCP tool call, retried after a timeout

**Status:** Draft for WG review, input to [issue #83](https://github.com/aaif/wg-observability-and-traceability/issues/83) (Part A)

**Last reviewed:** 2027-01-02

**Inputs:** [MCP specification 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28); [OTel GenAI and MCP conventions at `753c589`](https://github.com/open-telemetry/semantic-conventions-genai/tree/753c589d59b8e5d3224059f5579ed4d460d3da5d) (status: Development); [OTel HTTP conventions at `82c861e`](https://github.com/open-telemetry/semantic-conventions/tree/82c861ec20e96647fed8ed742270d25648f44c6a)

This example maps existing conventions. It proposes no new attributes. The traces are illustrative, not captured from a running system.

## Scenario

An agent's model asks once for the read-only tool `lookup_status`. The agent runtime sends the call to an MCP server over Streamable HTTP.

1. The runtime sends `tools/call` with JSON-RPC ID `7`. No response arrives within 5 seconds, so the client closes the request. On Streamable HTTP, [closing the response stream is the cancellation signal](https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/cancellation).
2. The runtime retries without asking the model. It sends a new `tools/call` with JSON-RPC ID `8`, which succeeds.

The model sees one tool call and one successful result.

## Three things to count separately

| Layer | Count here | Identified by |
| :-- | :-- | :-- |
| Logical tool call (what the model asked for) | 1 | `gen_ai.tool.call.id`, when the model or provider supplies one |
| MCP request | 2 | `jsonrpc.request.id` (`7`, then `8`) |
| HTTP request | 2 | one HTTP client span each |

The logical call is one `execute_tool` span because that span [covers the operation as the caller sees it, including automatic retries](https://github.com/open-telemetry/semantic-conventions-genai/blob/753c589d59b8e5d3224059f5579ed4d460d3da5d/docs/gen-ai/registry/spans/gen_ai.execute_tool.md).

If the first failure had gone back to the model, and the model had asked for the tool again, that would be a second logical call with its own `execute_tool` span.

## Trace mapping

The conventions allow two shapes, depending on whether the MCP instrumentation can detect the outer `execute_tool` span.

### Shape A: MCP fields go on the existing span

When MCP instrumentation can reliably detect that the tool execution is already traced, it [SHOULD NOT create a separate span and SHOULD add its attributes to the existing one](https://github.com/open-telemetry/semantic-conventions-genai/blob/753c589d59b8e5d3224059f5579ed4d460d3da5d/docs/mcp/registry/spans/mcp.client.md).

```text
invoke_agent order-assistant (INTERNAL, s1)
 |-- execute_tool lookup_status (INTERNAL, s2, parent=s1)      # logical call, plus MCP fields
     |-- POST (CLIENT, s3, parent=s2)                          # request 7, timeout
     |-- POST (CLIENT, s4, parent=s2)                          # request 8, success
     |-- tools/call lookup_status (SERVER, s5, parent=s2)      # request 8, if the server is instrumented
```

### Shape B: each MCP request has its own span

When the MCP instrumentation does not detect the outer span, each request gets an MCP client span.

```text
invoke_agent order-assistant (INTERNAL, s1)
 |-- execute_tool lookup_status (INTERNAL, s2, parent=s1)      # logical call
     |-- tools/call lookup_status (CLIENT, s3, parent=s2)      # request 7, timeout
     |   |-- POST (CLIENT, s4, parent=s3)
     |-- tools/call lookup_status (CLIENT, s5, parent=s2)      # request 8, success
         |-- POST (CLIENT, s6, parent=s5)
         |-- tools/call lookup_status (SERVER, s7, parent=s5)  # if the server is instrumented
```

Both diagrams omit HTTP server spans. They also assume request `7` left no server span. If it reached an instrumented server, there would be a second server span, with the same parent as the client-side request that caused it.

### Key attributes

| Span | Shape | Status | Attributes that matter here |
| :-- | :-- | :-- | :-- |
| `execute_tool lookup_status` | A and B | Unset | `gen_ai.operation.name=execute_tool`, `gen_ai.tool.name=lookup_status`, `gen_ai.tool.call.id` if supplied. No `error.type`, because the operation succeeded |
| Same span, added MCP fields | A | Unset | `mcp.method.name=tools/call`, `mcp.protocol.version=2026-07-28`, `network.transport=tcp`, `network.protocol.name=http`. For `jsonrpc.request.id`, see the gap below |
| `tools/call lookup_status`, request 7 | B | Error | `mcp.method.name=tools/call`, `gen_ai.operation.name=execute_tool`, `gen_ai.tool.name=lookup_status`, `jsonrpc.request.id=7`, `error.type=timeout` |
| `tools/call lookup_status`, request 8 | B | Unset | As above, with `jsonrpc.request.id=8` and no `error.type` |
| `POST`, request 7 | A and B | Error | `http.request.method=POST`, `error.type=timeout`. No `http.response.status_code`, because no response arrived |
| `POST`, request 8 | A and B | Unset | `http.request.method=POST`, `http.response.status_code=200` |

`timeout` stands for whatever low-cardinality error name the client reports. Tool arguments and results are opt-in and omitted here.

The logical span is not marked as an error because OTel says errors that were [retried or handled, letting the operation complete, SHOULD NOT be recorded on the span describing that operation](https://github.com/open-telemetry/semantic-conventions/blob/82c861ec20e96647fed8ed742270d25648f44c6a/docs/general/recording-errors.md). If every attempt had failed, it would be an error.

## An MCP retry is not an HTTP resend

`http.request.resend_count` is not set on the second `POST`. The HTTP conventions define a resend as [an HTTP client library sending more than one HTTP request to satisfy the same API call](https://github.com/open-telemetry/semantic-conventions/blob/82c861ec20e96647fed8ed742270d25648f44c6a/docs/http/http-spans.md#http-request-retries-and-redirects). Here the MCP client made two separate calls to its HTTP library, each carrying a different JSON-RPC message.

| | MCP retry (this example) | HTTP resend |
| :-- | :-- | :-- |
| Who repeats the work | MCP client or agent runtime | HTTP client library |
| JSON-RPC ID | New for each request | Unchanged, same message |
| `http.request.resend_count` | Not set | Set on each resent HTTP span |
| Over stdio | Can still happen | Does not apply |

Both can happen in one tool call. If the HTTP library had resent request `8`, there would be a third `POST` span with `http.request.resend_count=1`, and still two MCP requests.

## What the trace does not prove

A client timeout means the outcome of request `7` is unknown. It does not mean the tool did not run. The MCP specification warns that [the tool may already have run and that calling it again can repeat its effects](https://modelcontextprotocol.io/specification/2026-07-28/server/tools). Retrying is low risk here because `lookup_status` only reads. For a tool that writes, the same trace would be a reason to check for a duplicate action.

## Gaps and questions for review

1. **Attempts can disappear in Shape A.** `jsonrpc.request.id` holds one value, but two requests were sent, and the conventions do not say which ID to record. The failed attempt shows only as an HTTP span. Over stdio there is no HTTP span, so the client side of the trace may not show it at all.
2. **Nothing marks the second request as a retry in Shape B.** The two MCP spans share a parent, and the link between them is inferred from order. This document does not propose an attribute for it.
3. **Whether the MCP span is a kind of `execute_tool` span** is open in [semantic-conventions-genai#509](https://github.com/open-telemetry/semantic-conventions-genai/issues/509). Its answer could change which shape is preferred. In Shape B, all three client-side tool spans carry `gen_ai.operation.name=execute_tool`, so counting spans by that attribute gives three for one logical call.

Review question: should Part A show both shapes, or choose one as the default and note the other?

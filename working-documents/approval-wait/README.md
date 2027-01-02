# Approval wait: a live reader before the turn's span is exported (#84)

**Status:** Worked example for WG review, contribution to [issue #84](https://github.com/aaif/wg-observability-and-traceability/issues/84)
**Last updated:** 2026-12-25

A worked example for [#84](https://github.com/aaif/wg-observability-and-traceability/issues/84): an independent reader that sees only exported telemetry reports "waiting for approval" while the turn is still open. It then updates its view as later evidence arrives. Everything uses the stock OpenTelemetry Python SDK (1.39.1); there is no new transport and no second model.

## The fixture

`agent.py` runs the support workflow from #40 with a deliberate approval wait:

- **T1:** the user asks about order 1042, and the agent calls `lookup_order`.
- **T2:** the user asks for a ticket. The agent proposes action P1 (`create_ticket`) and waits for a person.

T1 and T2 belong to conversation C1 but are separate traces. While T2 waits, its `invoke_agent` span is open, so nothing about T2 has been exported as a span. The live evidence is one metadata-only log record, `agent.approval.waiting`, carrying what was observed, who observed it (`agent-runtime`), and which turn and action it concerns (T2, P1). Later records are `agent.approval.decided` (from the approver) and `ticket.receipt` (from the ticket service).

Identifiers like `fixture.turn.id` are fixture identities, as in #41, not proposed attribute names.

Export configuration (`telemetry.py`):

| Signal | Processor | Effect |
| --- | --- | --- |
| Spans | `BatchSpanProcessor`, SDK defaults | A span is exported only after it ends |
| Logs | `SimpleLogRecordProcessor` | Each record is exported when emitted |

Both exporters write JSON lines with an `exported_at` time, standing in for a backend. The reader sees those files and nothing else.

## The reader

`reader.py` reads the exported files once (post-run) or tails them (`--follow`, live). Both modes call the same `conclude`, so given the same evidence they reach the same conclusions. `--follow` reads the files once more after it stops polling, so its final answer covers what had arrived by then. A record that arrives later, such as a late receipt, leaves creation `unconfirmed` until the files are read again. Its rules:

- A record seen twice (same record id, or same span id) counts once, so a duplicate never adds an action or an attempt.
- Records are ordered by when they happened, not when they arrived, so a late record can't move an action backwards.
- A turn is complete only when its span has been exported. Silence, or a feed that stops, leaves it open.
- An approved action that ran is `confirmed` only with the ticket service's receipt. Without one it is `unconfirmed`.
- Two different decisions for one action (anxkhn's and mattheliu's case) aren't settled by time or by arrival order. The action is `conflicting_decisions` with both decisions listed, and its attempts and creation are still reported: a receipt still confirms creation, but it doesn't say which decision the run followed.

`fourtheye-listener.json` is a second reader with no code: a [fourtheye](https://github.com/akshit9162/fourtheye) listener that tails the log export and fires only on `agent.approval.waiting`.

## Results

Run on macOS, Python 3.13, local files, approval wait of 2 s:

| Measure | Result |
| --- | --- |
| "Waiting for approval" visible to the live reader after emission | 15–40 ms over 3 runs (the reader polls every 50 ms) |
| Visible before T2's span was exported | 2,064 ms, which is the approval wait plus the end of the turn |
| fourtheye listener, `tail -F` on the log export | fired within about 0.8 s of export, while T2 was open; 3 events seen, 1 matched |

How early a reader can know scales with how long the approval takes, and with how fast records are delivered: with the waiting record delivered first and the spans about 900 ms later, a run that was already over still showed a gap of about 900 ms (mattheliu's delayed-delivery runs on #84). With span export alone, the reader learns about the wait only after it is over.

Expected answers are in `expected/`, one file per outcome:

| Outcome | T2 | P1 state | Attempts | Creation |
| --- | --- | --- | --- | --- |
| `approved` | complete | approved | 1 | confirmed |
| `denied` | complete | denied | 0 (no tool span ever exists) | not_attempted |
| `no-receipt` | complete | approved | 1 | unconfirmed |
| `interrupted` (feed stops after the waiting record) | open | waiting_for_approval | 0 | (none) |

`test_fixture.py` checks #84's acceptance criteria against real runs:

- The live reader sees the wait while the turn is open, and its final view equals the post-run view. How long before the turn's export it sees the wait depends on delivery, so the test reports that gap as a timing measure and doesn't pass or fail on it.
- Report before decision: the approver answers only after the reader has reported the wait (`agent.py --decision-file`, `follow(on_waiting=...)`), and either answer then runs to the expected end, 9 approvals and 9 denials per test run.
- Every record delivered three times, in shuffled order, gives the same answer as one clean delivery (1 attempt, not 3).
- A feed cut off after the waiting record leaves T2 open and P1 waiting, not complete.
- A missing receipt leaves creation unconfirmed.
- A receipt that arrives after the live reader has exited (mattheliu's test): the live read ends at T2's completion and reports creation unconfirmed; a later read reports it confirmed, and the same receipt delivered again still gives 1 attempt.
- An approval and a denial with the same observed time, in both orders, with and without a receipt (anxkhn's and mattheliu's case): both orders give the same answer, `conflicting_decisions` with both listed, 1 attempt, and creation `confirmed` or `unconfirmed` from the receipt alone.

```sh
uv sync
uv run python -m unittest test_fixture -v
```

## Gaps found in stock instrumentation

1. **No live view from spans.** A span is exported when it ends, so an open turn is invisible in trace data. The live signal has to be a separate record, here a log record exported immediately.
2. **`Logger.emit` leaves `timestamp` unset** unless the caller passes one, and fills in only `observed_timestamp`. A reader that orders by event time must fall back to `observed_timestamp`, or instrumentation must set `timestamp`.
3. **Log records have no identity of their own.** Spans have a span id, but a redelivered log record can't be told apart from a second, identical event. The fixture adds `fixture.record.id`. Without something like it, "duplicate records don't create extra actions" can't be checked.
4. **There is no shared name for the proposed action.** The approval, the tool span and the receipt are tied together only by the fixture's `fixture.action.id`. A denied action has no tool span at all, so the approval record is the only place its identity lives (the P1 example in #41).

   An open OpenTelemetry proposal, [semantic-conventions-genai#844](https://github.com/open-telemetry/semantic-conventions-genai/pull/844), would cover part of this: one event per authorization decision, with an id that the tool span also carries. It defines approved and denied but not waiting, so the waiting record here stays an extension, and it doesn't link the receipt.

## What the telemetry can't show

The fixture separates two things a reader can observe:

- **Execution state:** P1 waiting, approved or denied, and whether T2 is still open.
- **Evidence:** whether the receipt was there when the reader looked. A live read can end before it arrives, so `unconfirmed` means "not seen yet", and a later read can change it.

It doesn't show a third, which gouda11-11 raised on #84. That a waiting record was visible to a reader doesn't show that the person who has to approve saw it, had the authority, or had time to act.

**Who follows up?** If the reader reports one attempt but ticket creation is still `unconfirmed`, the missing receipt alone doesn't justify a retry. The deploying organization should name a team to investigate, identify independent evidence it can check (such as a ticket service record linked to this specific request), and specify who can authorize a retry or escalation and what evidence closes the case. Without an owner, the reader can be right and the ticket may still go unchecked. The [organizational reconciliation assessment](https://github.com/aaif/wg-observability-and-traceability/pull/86) proposed in #86 is a template for writing this down.

## On the decision #84 asks for

This suggests a worked example is enough, and an optional live profile isn't needed yet. Stock log records already deliver the signal in milliseconds. What needs agreeing is small: the minimum event semantics (what was observed, by whom, for which turn and action), a record identity for de-duplication, and setting `timestamp`.

Not covered: AGNTCY Observe as a reference implementation, and an OTLP collector or backend between the exporter and the reader.

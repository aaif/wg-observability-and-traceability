"""The support workflow from #40, with a deliberate approval wait (#84).

Turn T1: the user asks about order 1042; the agent looks it up.
Turn T2: the user asks for a ticket; the agent proposes action P1 ("create this
ticket") and waits for a person to approve it. While it waits, the turn's span
is still open, so it has not been exported. The only live evidence is a
metadata-only log record, `agent.approval.waiting`.

    uv run agent.py --out out/approved --decision approve --wait 2
    uv run agent.py --out out/denied --decision deny
    uv run agent.py --out out/no-receipt --decision approve --no-receipt
    uv run agent.py --out out/live --decision-file out/decision   # waits until a person writes approve or deny there

Identifiers such as `fixture.turn.id` are fixture identities, not proposed
OpenTelemetry attribute names (see #41).
"""

import argparse
import time
import uuid
from pathlib import Path

from opentelemetry.trace import SpanKind

from telemetry import pipelines

CONVERSATION = "C1"


def wait_for_decision(a, timeout=60):
    """The approver's answer: after --wait, or once someone writes it to --decision-file."""
    if not a.decision_file:
        time.sleep(a.wait)
        return a.decision
    deadline = time.time() + timeout
    while time.time() < deadline:
        if a.decision_file.exists() and (answer := a.decision_file.read_text().strip()) in ("approve", "deny"):
            return answer
        time.sleep(0.02)
    raise TimeoutError(f"no decision in {a.decision_file} after {timeout} s")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--decision", choices=["approve", "deny"], default="approve")
    p.add_argument("--wait", type=float, default=2.0, help="seconds the approval takes")
    p.add_argument("--no-receipt", action="store_true", help="the ticket service never confirms creation")
    p.add_argument("--decision-file", type=Path,
                   help="wait for a person to write approve or deny to this file, instead of --wait and --decision")
    a = p.parse_args()

    tracer_provider, logger_provider = pipelines(a.out)
    tracer = tracer_provider.get_tracer("support-agent")
    log = logger_provider.get_logger("support-agent")

    def event(name, **attrs):
        # A record id lets a reader drop duplicate deliveries of the same record.
        log.emit(event_name=name, attributes={"fixture.record.id": uuid.uuid4().hex,
                                               "fixture.conversation.id": CONVERSATION, **attrs})

    # T1 and T2 belong to C1 but are separate traces.
    with tracer.start_as_current_span("invoke_agent", kind=SpanKind.INTERNAL, attributes={
            "fixture.conversation.id": CONVERSATION, "fixture.turn.id": "T1"}):
        with tracer.start_as_current_span("execute_tool lookup_order", attributes={
                "fixture.turn.id": "T1", "gen_ai.tool.name": "lookup_order"}):
            time.sleep(0.05)

    with tracer.start_as_current_span("invoke_agent", attributes={
            "fixture.conversation.id": CONVERSATION, "fixture.turn.id": "T2"}):
        ids = {"fixture.turn.id": "T2", "fixture.action.id": "P1", "fixture.action.kind": "create_ticket"}
        event("agent.approval.waiting", **ids, **{"fixture.observer": "agent-runtime"})
        decision = "approved" if wait_for_decision(a) == "approve" else "denied"
        event("agent.approval.decided", **ids, **{"fixture.observer": "approver", "fixture.decision": decision})
        if decision == "approved":
            # The attempt: a tool span exists only when the action runs.
            with tracer.start_as_current_span("execute_tool create_ticket", attributes={
                    **ids, "gen_ai.tool.name": "create_ticket"}):
                time.sleep(0.05)
            if not a.no_receipt:
                event("ticket.receipt", **ids, **{"fixture.observer": "ticket-service", "fixture.ticket.id": "TCK-77"})

    tracer_provider.shutdown()
    logger_provider.shutdown()


if __name__ == "__main__":
    main()

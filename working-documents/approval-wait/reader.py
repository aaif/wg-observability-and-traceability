"""An independent reader: it sees only exported telemetry (the two JSON-lines files).

    uv run reader.py out/approved            # post-run: read everything once
    uv run reader.py out/approved --follow   # live: tail the files while the agent runs

Both modes call the same `conclude`, so given the same evidence they reach the
same conclusions. The rules:

- A record seen twice (same record id, or same span id) counts once, so a
  duplicate never creates an extra action or attempt.
- Records are ordered by when they happened, not when they arrived, so a late
  record cannot move an action backwards.
- Silence is never completion: a turn is complete only once its span has been
  exported; until then it is "open", whatever else has or hasn't arrived.
- An approved, executed action is "created" only with the ticket service's
  receipt; without one it is "unconfirmed".
- Two different decisions for one action are not resolved by time or arrival
  order: the action is "conflicting_decisions" with both listed, and its
  attempts and creation are still reported.
"""

import argparse
import json
import sys
import time
from pathlib import Path


def read(path: Path):
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            pass  # a partly written last line; the next read gets it whole
    return rows


def when(r):
    # Logger.emit without a timestamp leaves it unset; observed_timestamp is always filled in.
    return r["timestamp"] or r["observed_timestamp"]


def conclude(rows):
    logs, spans = {}, {}
    for r in rows:
        if r["kind"] == "log":
            logs.setdefault(r["attributes"]["fixture.record.id"], r)
        else:
            spans.setdefault(r["span_id"], r)

    turns = {}
    for s in spans.values():
        t = s["attributes"].get("fixture.turn.id")
        if s["name"] == "invoke_agent" and t:
            turns[t] = "complete"
    actions = {}
    for r in sorted(logs.values(), key=when):
        a = r["attributes"]
        turns.setdefault(a["fixture.turn.id"], "open")
        act = actions.setdefault(a["fixture.action.id"], {"turn": a["fixture.turn.id"], "state": "proposed"})
        if r["event_name"] == "agent.approval.waiting" and act["state"] == "proposed":
            act["state"] = "waiting_for_approval"
            act["observed_by"] = a["fixture.observer"]
        elif r["event_name"] == "agent.approval.decided":
            act.setdefault("decisions", set()).add(a["fixture.decision"])
        elif r["event_name"] == "ticket.receipt":
            act["receipt"] = a["fixture.ticket.id"]
    for act_id, act in actions.items():
        decisions = sorted(act.pop("decisions", ()))
        if len(decisions) == 1:
            act["state"] = decisions[0]
        elif decisions:
            # Nothing in the records says which decision the execution followed, so no
            # winner is picked; both stay visible and the observed facts below still hold.
            act["state"] = "conflicting_decisions"
            act["decisions"] = decisions
        attempts = [s for s in spans.values() if s["attributes"].get("fixture.action.id") == act_id]
        act["attempts"] = len(attempts)
        if act["state"] in ("approved", "conflicting_decisions") and attempts:
            act["creation"] = "confirmed" if "receipt" in act else "unconfirmed"
        elif act["state"] == "denied":
            act["creation"] = "not_attempted"
    return {"turns": dict(sorted(turns.items())), "actions": actions}


def follow(out: Path, timeout: float, on_waiting=None):
    """Poll the exported files; report when 'waiting' is visible while its turn is still open.

    on_waiting, if given, is called once at that moment. A harness uses it to decide the
    approval only after the reader has reported the wait (report-before-decision).
    """
    seen_waiting = turn_exported = None
    first_emit = None
    deadline = time.time() + timeout
    while time.time() < deadline:
        rows = read(out / "logs.jsonl") + read(out / "spans.jsonl")
        c = conclude(rows)
        now = time.time_ns()
        if seen_waiting is None and any(a["state"] == "waiting_for_approval" and c["turns"].get(a["turn"]) == "open"
                                        for a in c["actions"].values()):
            seen_waiting = now
            first_emit = min(when(r) for r in rows if r.get("event_name") == "agent.approval.waiting")
            print(f"live: P1's waiting record is visible. The reader hasn't seen T2 end yet "
                  f"(seen {(now - first_emit) / 1e6:.0f} ms after emission).")
            if on_waiting:
                on_waiting()
        if c["turns"].get("T2") == "complete":
            turn_exported = now
            break
        time.sleep(0.05)
    # One more read after polling stops: the final answer covers what arrived by now, and
    # a record that arrives later (such as a late receipt) needs another read.
    result = {"conclusions": conclude(read(out / "logs.jsonl") + read(out / "spans.jsonl"))}
    if seen_waiting:
        result["waiting_seen_after_emission_ms"] = round((seen_waiting - first_emit) / 1e6)
    if seen_waiting and turn_exported:
        result["waiting_seen_before_turn_export_ms"] = round((turn_exported - seen_waiting) / 1e6)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--follow", action="store_true")
    p.add_argument("--timeout", type=float, default=30)
    a = p.parse_args()
    result = follow(a.out, a.timeout) if a.follow else {"conclusions": conclude(read(a.out / "logs.jsonl") + read(a.out / "spans.jsonl"))}
    json.dump(result, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()

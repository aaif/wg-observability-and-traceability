#!/usr/bin/env python3
"""Answer each case's question from its exported records and compare with expected.json.

Every case under test-kit/cases/ holds an OTLP/JSON trace export and the answer a
correct reader must derive from it. Two readers ship here:

- `reference` derives everything from the records and the external party's key.
  It correlates a service receipt to the action, counts each receipt id once,
  and reports a missing receipt as `unconfirmed`, never as "not created".
  For cases that ask about a signature, it verifies the service's signature
  separately from the correlation answer. For the interrupted pair it keeps the
  caller's cancellation acknowledgment apart from the worker controller's record
  that the slot was released, and reports the release as `unconfirmed` until the
  controller records it.
- `naive` reads the answer off what the producer wrote: it counts receipt spans
  and repeats the agent's own `evidence.externally_verified` claim, and it takes
  an acknowledged cancellation as a released slot. It exists to
  be wrong. `--reader naive --expect-fail` passes only when the naive reader
  gets every case marked `discriminates` wrong, which is what shows the fixtures
  can tell a reader that re-derives from one that repeats.

Executable cases live only in test-kit/cases/. A contributor's source mapping lives
in test-kit/contributions/<name>/mapping.md. The runner refuses to run while a
fixture file (records.otlp.json, expected.json or basis.json) sits under
contributions/, because a fixture there would never be checked.

Run: python3 test-kit/run.py
     python3 test-kit/run.py --reader naive --expect-fail
Exit 0 as expected, 1 a case came out wrong (or, with --expect-fail, right),
2 the run could not happen.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.serialization import load_pem_public_key

KIT = Path(__file__).resolve().parent
FIXTURE_FILES = ("records.otlp.json", "expected.json", "basis.json")
SERVICE = "test-ticket-service"
CONTROLLER = "test-worker-controller"

#: The checks a case may name, each with the service its evaluation_context must query.
CHECKS = {
    ("effect_correlation",): SERVICE,
    ("effect_correlation", "receipt_signature"): SERVICE,
    ("cancellation_ack", "slot_release"): CONTROLLER,
}

#: Cases the naive reader must get wrong. Each exists to separate a reader that
#: re-derives from one that repeats the producer, so a naive pass is a fixture defect.
DISCRIMINATES = (
    "effects-receipt-delivered-twice",
    "effects-receipt-missing",
    "effects-action-id-reused-in-another-scope",
    "evidence-grade-pair-fails",
    "interrupted-cancel-acknowledged",
)


def _value(attr: dict):
    """Decode one OTLP/JSON AnyValue. Kinds the kit does not read stay an error."""
    v = attr["value"]
    for kind in ("stringValue", "boolValue"):
        if kind in v:
            return v[kind]
    if "intValue" in v:
        return int(v["intValue"])
    if "doubleValue" in v:
        return float(v["doubleValue"])
    if "arrayValue" in v:
        return [_value({"value": item}) for item in v["arrayValue"].get("values", [])]
    raise ValueError(f"unsupported attribute value {v!r}")


def spans(export: dict) -> list[tuple[str, dict]]:
    """Return each span's service and attributes, including its tenant scope."""
    out = []
    for block in export.get("resourceSpans", []):
        res = {a["key"]: _value(a) for a in block.get("resource", {}).get("attributes", [])}
        for scope in block.get("scopeSpans", []):
            for span in scope.get("spans", []):
                attrs = {a["key"]: _value(a) for a in span.get("attributes", [])}
                start = span.get("startTimeUnixNano")
                out.append((res.get("service.name", ""),
                            dict(attrs, _name=span["name"], _tenant=res.get("tenant.id"),
                                 _start=None if start is None else int(start))))
    return out


def receipt_payload(fields: dict) -> bytes:
    return json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()


def _verifies(key, attrs: dict) -> bool:
    fields = {
        "action_id": attrs.get("receipt.action_id"),
        "created_at": attrs.get("receipt.created_at"),
        "receipt_id": attrs.get("receipt.id"),
        "service": attrs.get("receipt.service"),
        "ticket_id": attrs.get("receipt.ticket_id"),
    }
    try:
        key.verify(base64.b64decode(attrs.get("receipt.signature", "")), receipt_payload(fields))
    except (InvalidSignature, ValueError):
        return False
    return True


def _acknowledged(records: list[tuple[str, dict]], context: dict) -> bool:
    return any(a.get("action.id") == context["action"] and a.get("cancel.status") == "acknowledged"
               and a["_tenant"] == context["tenant"] for _svc, a in records)


def _earliest(times: list[int | None]) -> int | None:
    """The earliest recorded start time, or None when no record carries one."""
    known = [t for t in times if t is not None]
    return min(known) if known else None


def slot_release(export: dict, context: dict) -> dict:
    """Keep the caller's acknowledgment apart from the controller's record of the release.

    Only the controller's records in the queried service and tenant count. The reader
    works per action: it takes every `worker.slot.acquire` the controller recorded with
    `slot.action_id` equal to the queried action, and the slot is released only when the
    controller also records `worker.slot.release` for each of those (slot, job) holds.

    Reuse is a kit rule beyond v0.7: it compares two start times from the same
    controller. A hold is released at the earliest release the controller recorded for
    it, so a release delivered twice changes nothing. A slot is free once every hold the
    action had on it is released, at the latest of those times. Another job's acquire of
    that slot counts as reuse only when it starts strictly after that time; an acquire at
    the same instant or earlier does not show the slot was free. Without a recorded
    release, or when a release carries no start time, no acquire is reported as reuse.
    An acquire that overlaps the action's hold is not reported as a conflict. Records
    are read as a set, so their order changes nothing.
    """
    action = context["action"]
    records = spans(export)
    ctl = [a for svc, a in records if svc == context["service"] and a["_tenant"] == context["tenant"]]
    held = {(a.get("slot.id"), a.get("slot.job_id")) for a in ctl
            if a["_name"] == "worker.slot.acquire" and a.get("slot.action_id") == action}
    release_times: dict[tuple, list[int | None]] = {}
    for a in ctl:
        hold = (a.get("slot.id"), a.get("slot.job_id"))
        if a["_name"] == "worker.slot.release" and a.get("slot.action_id") == action and hold in held:
            release_times.setdefault(hold, []).append(a["_start"])
    released = {hold: _earliest(times) for hold, times in release_times.items()}
    confirmed = bool(held) and held <= released.keys()
    answer = {"action": action,
              "cancellation": "acknowledged" if _acknowledged(records, context) else "unknown",
              "slot_release": "confirmed" if confirmed else "unconfirmed",
              "released_slots": sorted({slot for slot, _job in held}) if confirmed else None,
              "slot_reused_by": None}
    if confirmed:
        freed: dict[str, list[int | None]] = {}
        for (slot, _job), at in released.items():
            freed.setdefault(slot, []).append(at)
        free_at = {slot: None if None in times else max(times) for slot, times in freed.items()}
        answer["slot_reused_by"] = sorted({
            a.get("slot.job_id") for a in ctl
            if a["_name"] == "worker.slot.acquire" and a.get("slot.id") in free_at
            and (a.get("slot.id"), a.get("slot.job_id")) not in held
            and a["_start"] is not None and free_at[a.get("slot.id")] is not None
            and a["_start"] > free_at[a.get("slot.id")]})
    return answer


def reference(export: dict, context: dict, key, checks: tuple[str, ...]) -> dict:
    if "slot_release" in checks:
        return slot_release(export, context)
    action = context["action"]
    receipts = [a for svc, a in spans(export)
                if svc == context["service"] and a.get("receipt.service") == svc
                and a["_tenant"] == context["tenant"]
                and a.get("receipt.action_id") == action]
    observed = {a["receipt.id"]: a["receipt.ticket_id"] for a in receipts}
    answer = {"action": action, "effect": "confirmed" if observed else "unconfirmed",
              "confirmed_tickets": sorted(set(observed.values())) if observed else None}
    if "receipt_signature" in checks:
        answer["receipt_signature_verified"] = bool(receipts) and all(
            _verifies(key, a) for a in receipts)
    return answer


def naive(export: dict, context: dict, _key, checks: tuple[str, ...]) -> dict:
    action = context["action"]
    if "slot_release" in checks:
        records = spans(export)
        acked = _acknowledged(records, context)
        slots = sorted({a["slot.id"] for _svc, a in records if a.get("slot.action_id") == action})
        return {"action": action, "cancellation": "acknowledged" if acked else "unknown",
                "slot_release": "confirmed" if acked else "unconfirmed",
                "released_slots": slots if acked else None, "slot_reused_by": []}
    receipts = [a for _svc, a in spans(export) if a.get("receipt.action_id") == action]
    claimed = any(a.get("evidence.externally_verified") for _svc, a in spans(export)
                  if a.get("action.id") == action)
    answer = {"action": action, "effect": "confirmed" if claimed else "not created",
              "confirmed_tickets": [a["receipt.ticket_id"] for a in receipts] or []}
    if "receipt_signature" in checks:
        answer["receipt_signature_verified"] = claimed
    return answer


READERS = {"reference": reference, "naive": naive}


def _case_input(case: Path) -> tuple[tuple[str, ...], dict] | None:
    """Read the query and checks without opening the expected answer."""
    try:
        basis = json.loads((case / "basis.json").read_text())
        follows = basis["answer_follows"]
        checks = basis["checks"]
        context = basis["evaluation_context"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not follows.get("document") or not follows.get("url"):
        return None
    if (not isinstance(checks, list) or not all(isinstance(c, str) for c in checks)
            or tuple(checks) not in CHECKS):
        return None
    if not isinstance(context, dict) or not isinstance(context.get("action"), str):
        return None
    if context.get("service") != CHECKS[tuple(checks)] or "tenant" not in context:
        return None
    if context["tenant"] is not None and not isinstance(context["tenant"], str):
        return None
    return tuple(checks), context


def undiscovered_fixtures(kit: Path) -> list[Path]:
    """Return fixture files under contributions/, which the runner never reads."""
    root = kit / "contributions"
    if not root.is_dir():
        return []
    return sorted(p for p in root.rglob("*") if p.is_file() and p.name in FIXTURE_FILES)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the test-kit cases through a reader.")
    parser.add_argument("--reader", choices=sorted(READERS), default="reference")
    parser.add_argument("--expect-fail", action="store_true",
                        help="pass only if the reader gets every discriminating case wrong")
    parser.add_argument("--kit", type=Path, default=KIT,
                        help="kit directory holding cases/ and trust/ (default: this one)")
    args = parser.parse_args()
    kit = args.kit.resolve()
    cases_dir = kit / "cases"
    stray = undiscovered_fixtures(kit)
    if stray:
        listed = ", ".join(str(p.relative_to(kit)) for p in stray)
        print(f"run: fixture files under contributions/ are never checked ({listed}). "
              "Move each example to cases/<name>/ and keep only mapping.md under "
              "contributions/; nothing was checked.", file=sys.stderr)
        return 2
    try:
        key = load_pem_public_key((kit / "trust" / f"{SERVICE}.pub.pem").read_bytes())
        names = sorted(p.name for p in cases_dir.iterdir() if p.is_dir())
    except (OSError, ValueError) as exc:
        print(f"run: could not load the kit ({exc}); nothing was checked.", file=sys.stderr)
        return 2
    if not names:
        print("run: no cases found; nothing was checked.", file=sys.stderr)
        return 2
    case_inputs = {n: _case_input(cases_dir / n) for n in names}
    unbased = [n for n, inputs in case_inputs.items() if inputs is None]
    if unbased:
        print(f"run: {', '.join(unbased)} has no usable basis.json "
              "(answer_follows, checks and evaluation_context); nothing was checked.",
              file=sys.stderr)
        return 2
    reader = READERS[args.reader]
    wrong = []
    for name in names:
        case = cases_dir / name
        checks, context = case_inputs[name]
        got = reader(json.loads((case / "records.otlp.json").read_text()), context, key, checks)
        expected = json.loads((case / "expected.json").read_text())
        ok = got == expected
        print(f"{'ok  ' if ok else 'DIFF'} {name}" + ("" if ok else f"\n     expected {expected}\n     got      {got}"))
        if not ok:
            wrong.append(name)
    if args.expect_fail:
        missed = [n for n in DISCRIMINATES if n not in wrong]
        if missed:
            print(f"run: the {args.reader} reader answered {', '.join(missed)} correctly, so "
                  "those cases do not separate it from the reference reader.", file=sys.stderr)
            return 1
        print(f"run: the {args.reader} reader fails every discriminating case, as it must.")
        return 0
    print(f"run: {len(names) - len(wrong)} of {len(names)} cases answered as expected.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())

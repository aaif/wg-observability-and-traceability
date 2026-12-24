#!/usr/bin/env python3
"""The interrupted pair separates "the caller acknowledged the cancellation" from "the slot was released".

The two cases hold the same records except the worker controller's release of slot W-3
and the follow-up job acquiring it. Their expected answers differ only in the slot
fields, and neither answer depends on the order the records arrive in.

Run: python3 test-kit/test_interrupted_pair.py
"""

from __future__ import annotations

import itertools
import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True  # importing run.py leaves no __pycache__ in the kit
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run import naive, reference  # noqa: E402

CASES = Path(__file__).resolve().parent / "cases"
ACK, RELEASED = "interrupted-cancel-acknowledged", "interrupted-slot-released"
SLOT_FIELDS = {"slot_release", "released_slots", "slot_reused_by"}


def load(name: str, file: str) -> dict:
    return json.loads((CASES / name / file).read_text())


def as_set(export: dict) -> set[tuple[str, str]]:
    """Each span as (service, canonical JSON), so order and grouping drop out."""
    out = set()
    for block in export["resourceSpans"]:
        service = next(a["value"]["stringValue"] for a in block["resource"]["attributes"]
                       if a["key"] == "service.name")
        for scope in block["scopeSpans"]:
            for span in scope["spans"]:
                out.add((service, json.dumps(span, sort_keys=True)))
    return out


def orderings(export: dict):
    """Every order of the blocks and of the spans within each block."""
    blocks = export["resourceSpans"]
    per_block = [list(itertools.permutations(b["scopeSpans"][0]["spans"])) for b in blocks]
    for block_order in itertools.permutations(range(len(blocks))):
        for spans in itertools.product(*(per_block[i] for i in block_order)):
            yield {"resourceSpans": [
                dict(blocks[i], scopeSpans=[dict(blocks[i]["scopeSpans"][0], spans=list(s))])
                for i, s in zip(block_order, spans)]}


class InterruptedPair(unittest.TestCase):
    def setUp(self) -> None:
        self.basis = load(ACK, "basis.json")
        self.context = self.basis["evaluation_context"]
        self.checks = tuple(self.basis["checks"])

    def answer(self, export: dict, reader=reference) -> dict:
        return reader(export, self.context, None, self.checks)

    def test_same_query_in_both_cases(self) -> None:
        self.assertEqual(load(ACK, "basis.json"), load(RELEASED, "basis.json"))

    def test_records_differ_only_by_the_release_and_the_follow_up_acquire(self) -> None:
        ack, released = as_set(load(ACK, "records.otlp.json")), as_set(load(RELEASED, "records.otlp.json"))
        self.assertLess(ack, released)
        extra = sorted((svc, json.loads(span)["name"]) for svc, span in released - ack)
        self.assertEqual(extra, [("test-worker-controller", "worker.slot.acquire"),
                                 ("test-worker-controller", "worker.slot.release")])

    def test_released_case_is_shuffled(self) -> None:
        export = load(RELEASED, "records.otlp.json")
        names = [b["resource"]["attributes"][0]["value"]["stringValue"] for b in export["resourceSpans"]]
        self.assertEqual(names, ["test-worker-controller", "support-agent"])
        for block in export["resourceSpans"]:
            starts = [int(s["startTimeUnixNano"]) for s in block["scopeSpans"][0]["spans"]]
            self.assertNotEqual(starts, sorted(starts))

    def test_expected_answers_differ_only_in_the_slot_fields(self) -> None:
        ack, released = load(ACK, "expected.json"), load(RELEASED, "expected.json")
        self.assertEqual(ack.keys(), released.keys())
        self.assertEqual({k for k in ack if ack[k] != released[k]}, SLOT_FIELDS)
        self.assertEqual(ack["cancellation"], "acknowledged")
        self.assertEqual(released["cancellation"], "acknowledged")

    def test_order_never_changes_the_answer(self) -> None:
        for name in (ACK, RELEASED):
            expected = load(name, "expected.json")
            count = 0
            for export in orderings(load(name, "records.otlp.json")):
                self.assertEqual(self.answer(export), expected, name)
                count += 1
            self.assertGreater(count, 1, name)

    def test_without_the_controller_records_the_released_case_reads_as_acknowledged_only(self) -> None:
        export = load(RELEASED, "records.otlp.json")
        for block in export["resourceSpans"]:
            spans = block["scopeSpans"][0]["spans"]
            block["scopeSpans"][0]["spans"] = [
                s for s in spans
                if s["name"] != "worker.slot.release"
                and not any(a["key"] == "slot.job_id" and a["value"]["stringValue"] == "J-2"
                            for a in s["attributes"])]
        self.assertEqual(self.answer(export), load(ACK, "expected.json"))

    def test_a_follow_up_acquire_alone_does_not_confirm_the_release(self) -> None:
        export = load(RELEASED, "records.otlp.json")
        for block in export["resourceSpans"]:
            block["scopeSpans"][0]["spans"] = [s for s in block["scopeSpans"][0]["spans"]
                                               if s["name"] != "worker.slot.release"]
        self.assertEqual(self.answer(export)["slot_release"], "unconfirmed")

    def test_naive_reader_reports_a_release_nobody_recorded(self) -> None:
        got = self.answer(load(ACK, "records.otlp.json"), reader=naive)
        self.assertEqual(got["slot_release"], "confirmed")
        self.assertNotEqual(got, load(ACK, "expected.json"))


if __name__ == "__main__":
    unittest.main()

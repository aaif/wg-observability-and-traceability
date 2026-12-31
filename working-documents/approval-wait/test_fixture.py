"""Checks #84's acceptance criteria against real runs of agent.py.

    uv run python -m unittest test_fixture -v
"""

import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from reader import conclude, follow, read

HERE = Path(__file__).parent
EXPECTED = {p.stem: json.loads(p.read_text()) for p in (HERE / "expected").glob("*.json")}


def run(out: Path, *args):
    subprocess.run([sys.executable, str(HERE / "agent.py"), "--out", str(out), "--wait", "0.3", *args], check=True)
    return read(out / "logs.jsonl") + read(out / "spans.jsonl")


class ApprovalWait(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_live_reader_sees_waiting_while_the_turn_is_open(self):
        out = self.tmp / "live"
        agent = subprocess.Popen([sys.executable, str(HERE / "agent.py"), "--out", str(out), "--wait", "1"])
        result = follow(out, timeout=20)
        agent.wait()
        # How long before the turn's export the wait was seen depends on how fast records are
        # delivered, so it is a timing measure, not a pass mark.
        self.assertIn("waiting_seen_before_turn_export_ms", result)
        print(f"waiting seen {result['waiting_seen_before_turn_export_ms']} ms before T2 was exported", file=sys.stderr)
        # Given the same evidence, the live and post-run readers agree.
        self.assertEqual(result["conclusions"], conclude(read(out / "logs.jsonl") + read(out / "spans.jsonl")))
        self.assertEqual(result["conclusions"], EXPECTED["approved"])

    def test_decision_comes_after_the_readers_report_and_either_branch_runs(self):
        # The approver answers only once the reader has reported the wait, so the reader saw
        # it while the action was still undecided, whichever way the decision then goes.
        for decision, expected in [("approve", "approved"), ("deny", "denied")] * 9:
            with self.subTest(decision):
                out = self.tmp / f"report-first-{uuid.uuid4().hex}"
                answer = out / "decision"
                agent = subprocess.Popen([sys.executable, str(HERE / "agent.py"), "--out", str(out), "--decision-file", str(answer)])
                result = follow(out, timeout=20, on_waiting=lambda: answer.write_text(decision))
                self.assertEqual(agent.wait(), 0)
                self.assertIn("waiting_seen_after_emission_ms", result, "the reader never reported the wait")
                self.assertEqual(result["conclusions"], EXPECTED[expected])

    def test_each_outcome_matches_its_expected_answers(self):
        for name, args in [("approved", []), ("denied", ["--decision", "deny"]), ("no-receipt", ["--no-receipt"])]:
            with self.subTest(name):
                self.assertEqual(conclude(run(self.tmp / name, *args)), EXPECTED[name])

    def test_duplicate_and_late_records_change_nothing(self):
        rows = run(self.tmp / "dup")
        noisy = [json.loads(json.dumps(r)) for r in rows * 3]  # separate copies, as redelivery gives
        random.Random(84).shuffle(noisy)  # every record three times, in arrival order unrelated to time
        self.assertEqual(conclude(noisy), EXPECTED["approved"])

    def test_receipt_delivered_after_follow_exits(self):
        out = self.tmp / "late-receipt"
        self.assertEqual(conclude(run(out)), EXPECTED["approved"])

        # Hold back just the receipt. T2 and the create_ticket span are already visible.
        logs = out / "logs.jsonl"
        lines = logs.read_bytes().splitlines(keepends=True)
        receipts = [line for line in lines if json.loads(line)["event_name"] == "ticket.receipt"]
        self.assertEqual(len(receipts), 1)
        lines.remove(receipts[0])
        logs.write_bytes(b"".join(lines))

        def reader(*args):
            cmd = [sys.executable, str(HERE / "reader.py"), str(out), *args]
            return json.loads(subprocess.check_output(cmd, timeout=10))["conclusions"]

        # The process must exit on T2 completion before its own timeout.
        self.assertEqual(reader("--follow", "--timeout", "60"), EXPECTED["no-receipt"])
        self.assertEqual(reader(), EXPECTED["no-receipt"])

        for delivery in ("late", "duplicate"):
            with self.subTest(delivery=delivery):
                with logs.open("ab") as stream:
                    stream.write(receipts[0])
                self.assertEqual(reader(), EXPECTED["approved"])

    def test_conflicting_decisions_stay_unresolved_in_either_order(self):
        # A denial with its own record id and the same observed time as the approval.
        for name, args, creation in [("conflict", [], "confirmed"), ("conflict-no-receipt", ["--no-receipt"], "unconfirmed")]:
            with self.subTest(name):
                rows = run(self.tmp / name, *args)
                approval = next(r for r in rows if r.get("event_name") == "agent.approval.decided")
                denial = json.loads(json.dumps(approval))
                denial["attributes"]["fixture.record.id"] = uuid.uuid4().hex
                denial["attributes"]["fixture.decision"] = "denied"
                i = rows.index(approval)
                orders = [rows[: i + 1] + [denial] + rows[i + 1 :], rows[:i] + [denial] + rows[i:]]
                first, second = (conclude(o) for o in orders)
                self.assertEqual(first, second)  # neither arrival order nor a timestamp picks a winner
                p1 = first["actions"]["P1"]
                self.assertEqual(p1["state"], "conflicting_decisions")
                self.assertEqual(p1["decisions"], ["approved", "denied"])
                self.assertEqual(p1["attempts"], 1)
                self.assertEqual(p1["creation"], creation)

    def _approved_export(self):
        self.addCleanup(shutil.rmtree, self.tmp)
        source = self.tmp / "source"
        self.assertEqual(conclude(run(source)), EXPECTED["approved"])
        lines = (source / "logs.jsonl").read_bytes().splitlines(keepends=True)
        waiting = next(line for line in lines if json.loads(line)["event_name"] == "agent.approval.waiting")
        return lines, waiting, (source / "spans.jsonl").read_bytes()

    def test_receipt_delivered_during_final_read(self):
        lines, waiting, spans_data = self._approved_export()
        (receipt,) = [line for line in lines if json.loads(line)["event_name"] == "ticket.receipt"]
        lines.remove(receipt)

        for start in ("complete", "waiting"):
            with self.subTest(start=start):
                out = self.tmp / start
                out.mkdir()
                logs, spans = out / "logs.jsonl", out / "spans.jsonl"

                def finish_turn():
                    logs.write_bytes(b"".join(lines))
                    spans.write_bytes(spans_data)

                if start == "waiting":
                    logs.write_bytes(waiting)
                else:
                    finish_turn()

                # Arm delivery only after the reader has actually concluded
                # that T2 is complete without a receipt. File order can vary.
                last = None
                delivered = False

                def observe(rows):
                    nonlocal last
                    last = conclude(rows)
                    return last

                def read_with_delivery(path):
                    nonlocal delivered
                    if path == logs and last == EXPECTED["no-receipt"] and not delivered:
                        with logs.open("ab") as stream:
                            stream.write(receipt)
                        delivered = True
                    return read(path)

                with patch("reader.conclude", observe), patch("reader.read", read_with_delivery):
                    result = follow(out, timeout=5, on_waiting=finish_turn)
                self.assertTrue(delivered, "no log read after T2 completed without a receipt")
                self.assertEqual("waiting_seen_before_turn_export_ms" in result, start == "waiting")
                self.assertEqual(result["conclusions"], EXPECTED["approved"])

    def test_final_read_after_poll_timeout(self):
        lines, waiting, spans_data = self._approved_export()
        logs = self.tmp / "logs.jsonl"
        logs.write_bytes(waiting)

        # Advance only the reader's clock after it reports the wait. The
        # decision, receipt and spans must be picked up by the final read.
        def finish_at_timeout():
            clock.time.return_value = time.time() + 60
            logs.write_bytes(b"".join(lines))
            (self.tmp / "spans.jsonl").write_bytes(spans_data)

        with patch("reader.time", wraps=time) as clock:
            result = follow(self.tmp, timeout=5, on_waiting=finish_at_timeout)
        self.assertIn("waiting_seen_after_emission_ms", result)
        self.assertNotIn("waiting_seen_before_turn_export_ms", result)
        self.assertEqual(result["conclusions"], EXPECTED["approved"])

    def test_an_interrupted_feed_is_not_completion(self):
        rows = run(self.tmp / "cut")
        # The feed stops after the waiting record: no decision, no receipt, no T2 spans.
        waiting = next(r for r in rows if r.get("event_name") == "agent.approval.waiting")
        kept = [r for r in rows if r["kind"] == "span" and r["attributes"].get("fixture.turn.id") == "T1"] + [waiting]
        self.assertEqual(conclude(kept), EXPECTED["interrupted"])


if __name__ == "__main__":
    unittest.main()

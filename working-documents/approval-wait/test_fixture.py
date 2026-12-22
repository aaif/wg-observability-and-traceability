"""Checks #84's acceptance criteria against real runs of agent.py.

    uv run python -m unittest test_fixture -v
"""

import json
import random
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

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
        self.assertGreater(result["waiting_seen_before_turn_export_ms"], 500)
        # Given the same evidence, the live and post-run readers agree.
        self.assertEqual(result["conclusions"], conclude(read(out / "logs.jsonl") + read(out / "spans.jsonl")))
        self.assertEqual(result["conclusions"], EXPECTED["approved"])

    def test_each_outcome_matches_its_expected_answers(self):
        for name, args in [("approved", []), ("denied", ["--decision", "deny"]), ("no-receipt", ["--no-receipt"])]:
            with self.subTest(name):
                self.assertEqual(conclude(run(self.tmp / name, *args)), EXPECTED[name])

    def test_duplicate_and_late_records_change_nothing(self):
        rows = run(self.tmp / "dup")
        noisy = [json.loads(json.dumps(r)) for r in rows * 3]  # separate copies, as redelivery gives
        random.Random(84).shuffle(noisy)  # every record three times, in arrival order unrelated to time
        self.assertEqual(conclude(noisy), EXPECTED["approved"])

    def test_an_interrupted_feed_is_not_completion(self):
        rows = run(self.tmp / "cut")
        # The feed stops after the waiting record: no decision, no receipt, no T2 spans.
        waiting = next(r for r in rows if r.get("event_name") == "agent.approval.waiting")
        kept = [r for r in rows if r["kind"] == "span" and r["attributes"].get("fixture.turn.id") == "T1"] + [waiting]
        self.assertEqual(conclude(kept), EXPECTED["interrupted"])


if __name__ == "__main__":
    unittest.main()

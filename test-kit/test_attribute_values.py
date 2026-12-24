#!/usr/bin/env python3
"""The OTLP attribute reader: each supported kind decodes, anything else stays an error.

Run: python3 test-kit/test_attribute_values.py
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True  # importing run.py leaves no __pycache__ in the kit
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run import _value, spans  # noqa: E402


def attr(value: dict) -> dict:
    return {"key": "k", "value": value}


def array(*values: dict) -> dict:
    return {"arrayValue": {"values": list(values)}}


class AttributeValues(unittest.TestCase):
    def test_scalars_are_unchanged(self) -> None:
        self.assertEqual(_value(attr({"stringValue": "P1"})), "P1")
        self.assertIs(_value(attr({"boolValue": False})), False)
        self.assertEqual(_value(attr({"intValue": "42"})), 42)
        self.assertIs(type(_value(attr({"intValue": "42"}))), int)

    def test_double(self) -> None:
        self.assertEqual(_value(attr({"doubleValue": 0.321})), 0.321)
        self.assertIs(type(_value(attr({"doubleValue": 2}))), float)

    def test_double_written_as_a_string(self) -> None:
        # OTLP/JSON writes NaN and the infinities as strings; they must come back as floats.
        nan = _value(attr({"doubleValue": "NaN"}))
        self.assertIs(type(nan), float)
        self.assertTrue(math.isnan(nan))
        for text, expected in (("Infinity", math.inf), ("-Infinity", -math.inf)):
            with self.subTest(text=text):
                got = _value(attr({"doubleValue": text}))
                self.assertIs(type(got), float)
                self.assertEqual(got, expected)

    def test_array_of_strings(self) -> None:
        self.assertEqual(_value(attr(array({"stringValue": "a"}, {"stringValue": "b"}))),
                         ["a", "b"])

    def test_empty_array(self) -> None:
        self.assertEqual(_value(attr({"arrayValue": {}})), [])
        self.assertEqual(_value(attr(array())), [])

    def test_nested_array(self) -> None:
        nested = array(array({"stringValue": "a"}), array(array({"intValue": "1"})))
        self.assertEqual(_value(attr(nested)), [["a"], [[1]]])

    def test_array_with_mixed_supported_kinds(self) -> None:
        mixed = array({"stringValue": "s"}, {"boolValue": True}, {"intValue": "2"},
                      {"doubleValue": 0.5}, array({"boolValue": False}))
        self.assertEqual(_value(attr(mixed)), ["s", True, 2, 0.5, [False]])

    def test_unsupported_kinds_still_raise(self) -> None:
        for value in ({}, {"kvlistValue": {"values": []}}, {"bytesValue": "AAE="},
                      {"unknownValue": "x"}):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "unsupported attribute value"):
                    _value(attr(value))

    def test_array_holding_an_unsupported_value_raises(self) -> None:
        for bad in ({"kvlistValue": {"values": []}}, array({"stringValue": "a"}, {"bytesValue": "AAE="})):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "unsupported attribute value"):
                    _value(attr(array({"stringValue": "ok"}, bad)))

    def test_spans_reads_double_and_array_attributes(self) -> None:
        export = {"resourceSpans": [{
            "resource": {"attributes": [
                {"key": "service.name", "value": {"stringValue": "test-ticket-service"}}]},
            "scopeSpans": [{"spans": [{"name": "ticket.create.receipt", "attributes": [
                {"key": "receipt.id", "value": {"stringValue": "R-1"}},
                {"key": "latency.seconds", "value": {"doubleValue": 0.25}},
                {"key": "labels", "value": array({"stringValue": "a"}, {"intValue": "3"})},
            ]}]}],
        }]}
        [(service, attrs)] = spans(export)
        self.assertEqual(service, "test-ticket-service")
        self.assertEqual(attrs["latency.seconds"], 0.25)
        self.assertEqual(attrs["labels"], ["a", 3])


if __name__ == "__main__":
    unittest.main()

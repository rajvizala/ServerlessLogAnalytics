import copy
import json
import unittest
from pathlib import Path

from src.event_schema import EventValidationError, validate_event


class EventSchemaTests(unittest.TestCase):
    def setUp(self):
        fixture = Path(__file__).resolve().parents[1] / "fixtures" / "event-v1.json"
        self.event = json.loads(fixture.read_text(encoding="utf-8"))

    def test_documented_example_is_valid_and_unchanged(self):
        original = copy.deepcopy(self.event)
        self.assertIsNone(validate_event(self.event))
        self.assertEqual(self.event, original)

    def test_optional_attributes_and_fractional_seconds(self):
        del self.event["attributes"]
        self.event["timestamp"] = "2024-02-29T23:59:59.123456Z"
        validate_event(self.event)

    def test_required_fields_and_extra_fields(self):
        for field in self.event.keys() - {"attributes"}:
            with self.subTest(field=field), self.assertRaises(EventValidationError):
                event = self.event.copy()
                del event[field]
                validate_event(event)
        with self.assertRaises(EventValidationError):
            validate_event({**self.event, "event_id": "producer-supplied"})

    def test_non_objects(self):
        for value in (None, [], "event", 1):
            with self.subTest(value=value), self.assertRaises(EventValidationError):
                validate_event(value)

    def test_invalid_field_values(self):
        invalid = {
            "schema_version": [True, 1.0, "1", 2],
            "timestamp": [
                None, "2026-02-29T00:00:00Z", "2026-12-18T24:00:00Z",
                "2026-12-18T00:00:60Z", "2026-12-18T00:00:00+00:00",
                "2026-12-18T00:00:00.1234567Z",
            ],
            "severity": [[], "WARNING", "info"],
            "service": [None, "-example", "éxample", "x" * 64],
            "message": [None, "", " ", "line\nbreak", "x" * 1025, "\ud800"],
            "attributes": [
                None, [], {"x": {}}, {"x": 1}, {"": "value"}, {1: "value"},
                {"x" * 65: "value"}, {"x": "x" * 257},
                {str(index): "value" for index in range(17)},
            ],
        }
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(EventValidationError):
                        validate_event({**self.event, field: value})

    def test_inclusive_length_limits(self):
        validate_event({
            **self.event,
            "service": "s" * 63,
            "message": "é" * 1024,
            "attributes": {str(i).zfill(64): "x" * 256 for i in range(16)},
        })

    def test_errors_omit_input_values_and_unknown_keys(self):
        marker = "synthetic-sensitive-marker"
        for event in ({**self.event, marker: True}, {**self.event, "timestamp": marker}):
            with self.assertRaises(EventValidationError) as error:
                validate_event(event)
            self.assertNotIn(marker, str(error.exception))

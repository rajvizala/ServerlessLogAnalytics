import json
import unittest
from pathlib import Path

from scripts.generate_logs import generate_logs
from src.event_schema import validate_event
from src.log_batch import (
    MAX_BATCH_BYTES,
    MAX_RECORD_BYTES,
    MAX_RECORDS,
    BatchLimitError,
    parse_batch,
)


class LogBatchTests(unittest.TestCase):
    def test_fixture_is_reproducible_and_redacted(self):
        fixture = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic-logs.ndjson"
        self.assertEqual(fixture.read_bytes(), generate_logs(5))
        records = parse_batch(fixture.read_bytes())
        self.assertEqual([record.line_number for record in records], list(range(1, 6)))
        self.assertEqual(
            [record.event["severity"] for record in records],
            ["INFO", "DEBUG", "WARN", "ERROR", "CRITICAL"],
        )
        for raw, parsed in zip(fixture.read_bytes().splitlines(), records):
            event = json.loads(raw)
            self.assertIsNone(parsed.error)
            self.assertEqual(parsed.event, {
                **event,
                "message": "[REDACTED]",
                "attributes": {"operation": event["attributes"]["operation"]},
            })
            validate_event(parsed.event)

    def test_unknown_attributes_and_operation_are_dropped(self):
        event = json.loads(generate_logs(1))
        event["attributes"] = {"operation": "private-data", "API-KEY": "private-data"}
        result = parse_batch(json.dumps(event).encode())[0]
        self.assertNotIn("attributes", result.event)
        self.assertNotIn("private-data", repr(result))

    def test_malformed_lines_do_not_expose_data_or_shift_positions(self):
        malformed = [
            (b'{"private-data":', "invalid_json"),
            (b'{"private-data": "\xff"}', "invalid_utf8"),
            (b'{"private-data":1,"private-data":2}', "invalid_json"),
            (b'{"attributes":{"x":1,"x":2}}', "invalid_json"),
            (b'{"private-data":NaN}', "invalid_json"),
            (b'{"private-data":Infinity}', "invalid_json"),
            (b"", "invalid_json"),
            (b"[]", "invalid_event"),
            (b'{"private-data":true}', "invalid_event"),
            (b"x" * (MAX_RECORD_BYTES + 1), "record_too_large"),
        ]
        payload = b"\n".join(line for line, _ in malformed) + b"\n" + generate_logs(1)
        results = parse_batch(payload)
        for number, (result, (_, error)) in enumerate(zip(results, malformed), 1):
            with self.subTest(line=number):
                self.assertEqual((result.line_number, result.error), (number, error))
                self.assertIsNone(result.event)
                self.assertNotIn("private-data", repr(result))
        self.assertEqual(results[-1].line_number, len(malformed) + 1)
        self.assertIsNone(results[-1].error)
        self.assertIsNotNone(results[-1].event)

    def test_crlf_and_optional_final_newline(self):
        payload = generate_logs(2)
        self.assertEqual(parse_batch(payload.replace(b"\n", b"\r\n")), parse_batch(payload))
        self.assertEqual(parse_batch(payload[:-1]), parse_batch(payload))

    def test_batch_and_record_limits(self):
        self.assertEqual(len(parse_batch(generate_logs(MAX_RECORDS))), MAX_RECORDS)
        for payload in (b"", b"x" * (MAX_BATCH_BYTES + 1), b"x\n" * (MAX_RECORDS + 1)):
            with self.subTest(size=len(payload)), self.assertRaises(BatchLimitError):
                parse_batch(payload)
        record = generate_logs(1).rstrip(b"\n").ljust(MAX_RECORD_BYTES)
        self.assertIsNone(parse_batch(record)[0].error)

    def test_generator_rejects_out_of_bounds_counts(self):
        for count in (0, MAX_RECORDS + 1):
            with self.assertRaises(ValueError):
                generate_logs(count)

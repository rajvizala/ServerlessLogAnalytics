"""Decode bounded NDJSON batches and minimize records before storage."""

import json
from dataclasses import dataclass

from .event_schema import EventValidationError, validate_event

MAX_BATCH_BYTES = 1024 * 1024
MAX_RECORD_BYTES = 16 * 1024
MAX_RECORDS = 1000
REDACTED_MESSAGE = "[REDACTED]"
_SAFE_OPERATIONS = {"checkout", "healthcheck", "inventory"}


class BatchLimitError(ValueError):
    """The entire batch is outside the accepted size or record count."""


class _InvalidJSON(ValueError):
    pass


@dataclass(frozen=True)
class ParsedRecord:
    line_number: int
    event: dict | None = None
    error: str | None = None


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise _InvalidJSON
        fields[key] = value
    return fields


def _reject_constant(_value: str) -> None:
    raise _InvalidJSON


def parse_batch(payload: bytes) -> list[ParsedRecord]:
    """Return ordered redacted events or stable error codes by physical line."""
    if len(payload) > MAX_BATCH_BYTES:
        raise BatchLimitError("batch exceeds byte limit")
    lines = payload.split(b"\n", MAX_RECORDS + 1)
    if lines[-1] == b"":
        lines.pop()
    if not 1 <= len(lines) <= MAX_RECORDS:
        raise BatchLimitError("batch must contain 1 to 1000 records")

    return [_parse_record(line, number) for number, line in enumerate(lines, 1)]


def _parse_record(line: bytes, number: int) -> ParsedRecord:
    if len(line) > MAX_RECORD_BYTES:
        return ParsedRecord(number, error="record_too_large")
    try:
        decoded = line.decode("utf-8")
    except UnicodeDecodeError:
        return ParsedRecord(number, error="invalid_utf8")
    try:
        event = json.loads(
            decoded, object_pairs_hook=_unique_fields, parse_constant=_reject_constant
        )
    except (ValueError, RecursionError):
        return ParsedRecord(number, error="invalid_json")
    try:
        validate_event(event)
    except EventValidationError:
        return ParsedRecord(number, error="invalid_event")
    return ParsedRecord(number, event=_redact_event(event))


def _redact_event(event: dict) -> dict:
    redacted = {
        "schema_version": event["schema_version"],
        "timestamp": event["timestamp"],
        "severity": event["severity"],
        "service": event["service"],
        "message": REDACTED_MESSAGE,
    }
    operation = event.get("attributes", {}).get("operation")
    if operation in _SAFE_OPERATIONS:
        redacted["attributes"] = {"operation": operation}
    return redacted

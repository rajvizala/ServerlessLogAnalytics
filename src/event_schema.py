"""Validate a single decoded v1 application log record."""

import re
from datetime import datetime


class EventValidationError(ValueError):
    """A schema violation whose message is safe to report without the input."""


_FIELDS = {"schema_version", "timestamp", "severity", "service", "message"}
_SEVERITIES = {"DEBUG", "INFO", "WARN", "ERROR", "CRITICAL"}
_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?Z"
)
_SERVICE = re.compile(r"[a-z][a-z0-9-]{0,62}")


def validate_event(event: object) -> None:
    """Raise EventValidationError on a violation without mutating the record."""
    if not isinstance(event, dict):
        raise EventValidationError("event must be an object")
    if _FIELDS - event.keys() or event.keys() - (_FIELDS | {"attributes"}):
        raise EventValidationError("event fields do not match the schema")
    if type(event["schema_version"]) is not int or event["schema_version"] != 1:
        raise EventValidationError("unsupported schema version")

    timestamp = event["timestamp"]
    if not isinstance(timestamp, str) or not _TIMESTAMP.fullmatch(timestamp):
        raise EventValidationError("timestamp must use the UTC Z format")
    try:
        datetime.fromisoformat(timestamp[:-1] + "+00:00")
    except ValueError:
        raise EventValidationError("timestamp is not a valid date and time") from None

    severity = event["severity"]
    if not isinstance(severity, str) or severity not in _SEVERITIES:
        raise EventValidationError("invalid severity")
    service = event["service"]
    if not isinstance(service, str) or not _SERVICE.fullmatch(service):
        raise EventValidationError("invalid service name")
    _validate_text(event["message"], 1024, "invalid message")

    attributes = event.get("attributes", {})
    if not isinstance(attributes, dict) or len(attributes) > 16:
        raise EventValidationError("attributes must be an object with at most 16 entries")
    for key, value in attributes.items():
        _validate_text(key, 64, "invalid attribute name")
        _validate_text(value, 256, "invalid attribute value")


def _validate_text(value: object, limit: int, error: str) -> None:
    if not isinstance(value, str) or not 1 <= len(value) <= limit:
        raise EventValidationError(error)
    if not value.isprintable() or not value.strip():
        raise EventValidationError(error)

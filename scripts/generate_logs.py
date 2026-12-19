"""Write deterministic synthetic v1 application logs as UTF-8 NDJSON."""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone

from src.log_batch import MAX_RECORDS

_START = datetime(2026, 12, 18, 14, tzinfo=timezone.utc)
_SCENARIOS = (
    ("checkout", "INFO"),
    ("healthcheck", "DEBUG"),
    ("inventory", "WARN"),
    ("checkout", "ERROR"),
    ("inventory", "CRITICAL"),
)


def generate_logs(count: int) -> bytes:
    if not 1 <= count <= MAX_RECORDS:
        raise ValueError(f"count must be between 1 and {MAX_RECORDS}")
    lines = []
    for index in range(count):
        operation, severity = _SCENARIOS[index % len(_SCENARIOS)]
        timestamp = _START + timedelta(minutes=index)
        event = {
            "schema_version": 1,
            "timestamp": timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "severity": severity,
            "service": f"example-{operation}",
            "message": f"Synthetic {operation} event for simulation-user-{index}",
            "attributes": {"operation": operation, "email": f"test-{index}@example.invalid"},
        }
        lines.append(json.dumps(event, separators=(",", ":")))
    return ("\n".join(lines) + "\n").encode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=len(_SCENARIOS))
    args = parser.parse_args()
    try:
        payload = generate_logs(args.count)
    except ValueError as error:
        parser.error(str(error))
    sys.stdout.buffer.write(payload)


if __name__ == "__main__":
    main()

"""Rebuild the public, minimized dashboard fixture with python -m scripts.export_demo."""

import json
from pathlib import Path

from scripts.generate_logs import generate_logs
from src.ingest import ObjectVersion
from src.log_batch import parse_batch


def export():
    events = []
    source = ObjectVersion("synthetic", "raw/example.ndjson", "v1")
    lines = generate_logs(120).splitlines()
    for minute, volume in enumerate([4, 7, 3, 6, 9, 5, 4, 8, 6, 3, 7, 5]):
        for line in range(minute * 10, minute * 10 + volume):
            events.append(lines[line])

    failed = json.loads(lines[117])
    failed["severity"] = "ERR"
    payload = b"\n".join(events + [json.dumps(failed).encode()])
    records = parse_batch(payload)
    assert records[-1].error == "invalid_event"

    def public_row(record, origin):
        event = record.event
        return {
            "id": origin.event_id(record.line_number),
            "time": event["timestamp"][11:16],
            "severity": event["severity"],
            "service": event["service"].removeprefix("example-"),
        }

    failed["severity"] = "ERROR"
    correction = parse_batch(json.dumps(failed).encode())[0]
    repair = ObjectVersion("synthetic", "raw/repair.ndjson", "v1")
    data = {
        "accepted": [public_row(row, source) for row in records[:-1]],
        "repair": public_row(correction, repair),
        "line": records[-1].line_number,
    }
    return "const sample = " + json.dumps(data, indent=2) + ";\n"


if __name__ == "__main__":
    Path("demo/sample.js").write_text(export(), encoding="utf-8")

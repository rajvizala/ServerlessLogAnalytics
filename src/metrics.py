"""Emit low-cardinality ingestion metrics using CloudWatch EMF."""

import json
import time
from contextlib import contextmanager

_NAMESPACE = "ServerlessLogAnalytics"
_COUNTERS = {"inserted": "Inserted", "duplicates": "Duplicates", "rejected": "Rejected"}


@contextmanager
def observe(operation: str):
    start = time.monotonic()
    metrics = {"Succeeded": 0, "Failed": 0}
    try:
        yield metrics
    except Exception:
        metrics["Failed"] = 1
        raise
    else:
        metrics["Succeeded"] = 1
    finally:
        metrics["Duration"] = round((time.monotonic() - start) * 1000, 3)
        document = {
            "_aws": {
                "Timestamp": time.time_ns() // 1_000_000,
                "CloudWatchMetrics": [{
                    "Namespace": _NAMESPACE,
                    "Dimensions": [["Operation"]],
                    "Metrics": [
                        {"Name": name, "Unit": "Milliseconds" if name == "Duration" else "Count"}
                        for name in metrics
                    ],
                }],
            },
            "Operation": operation,
            **metrics,
        }
        print(json.dumps(document, separators=(",", ":")))


def record_counts(metrics: dict, counts: dict[str, int]) -> None:
    metrics.update({name: counts[key] for key, name in _COUNTERS.items()})

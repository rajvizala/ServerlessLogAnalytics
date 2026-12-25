"""Manually replay an ingestion failure from the trusted SQS destination."""

import json

from .ingest import NotificationError, ingest_notification
from .metrics import observe, record_counts


def replay_failure(body: str, *, bucket: str, s3, table) -> dict[str, int]:
    """Replay the original notification. The operator owns queue acknowledgement."""
    with observe("Replay") as metrics:
        try:
            failure = json.loads(body)
            if failure["version"] != "1.0":
                raise ValueError
            notification = failure["requestPayload"]
        except (KeyError, TypeError, ValueError, RecursionError):
            raise NotificationError("invalid Lambda failure record") from None
        counts = ingest_notification(notification, bucket=bucket, s3=s3, table=table)
        record_counts(metrics, counts)
    return counts

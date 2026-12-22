"""Manually replay an ingestion failure from the trusted SQS destination."""

import json

from .ingest import NotificationError, ingest_notification


def replay_failure(body: str, *, bucket: str, s3, table) -> dict[str, int]:
    """Replay the original notification. The operator owns queue acknowledgement."""
    try:
        failure = json.loads(body)
        if failure["version"] != "1.0":
            raise ValueError
        notification = failure["requestPayload"]
    except (KeyError, TypeError, ValueError, RecursionError):
        raise NotificationError("invalid Lambda failure record") from None
    return ingest_notification(notification, bucket=bucket, s3=s3, table=table)

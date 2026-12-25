"""Ingest immutable S3 object versions into the log-event table."""

import hashlib
import json
import os
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import unquote_plus

from .log_batch import MAX_BATCH_BYTES, parse_batch
from .metrics import observe, record_counts


class NotificationError(ValueError):
    """An unexpected notification or object response."""


@dataclass(frozen=True)
class ObjectVersion:
    bucket: str
    key: str
    version: str

    def event_id(self, line_number: int) -> str:
        identity = json.dumps(
            [self.bucket, self.key, self.version, line_number], separators=(",", ":")
        )
        return hashlib.sha256(identity.encode("ascii")).hexdigest()


def _sources(notification: dict, bucket: str) -> list[ObjectVersion]:
    try:
        records = notification["Records"]
        if not isinstance(records, list) or not records:
            raise ValueError
        sources = []
        for record in records:
            major, minor = record["eventVersion"].split(".", 1)
            if (
                record["eventSource"] != "aws:s3"
                or major != "2"
                or not minor.isascii()
                or not minor.isdecimal()
                or not record["eventName"].startswith("ObjectCreated:")
            ):
                raise ValueError
            source = record["s3"]
            obj = source["object"]
            key = unquote_plus(obj["key"], errors="strict")
            version = obj["versionId"]
            if (
                source["bucket"]["name"] != bucket
                or not key.startswith("raw/")
                or key == "raw/"
                or not isinstance(version, str)
                or not version
                or version == "null"
            ):
                raise ValueError
            sources.append(ObjectVersion(bucket, key, version))
        return sources
    except (AttributeError, KeyError, TypeError, ValueError):
        raise NotificationError("invalid S3 object-created notification") from None


def ingest_notification(notification: dict, *, bucket: str, s3, table) -> dict[str, int]:
    """Process a notification using injected S3 and DynamoDB clients."""
    counts = {"inserted": 0, "duplicates": 0, "rejected": 0}
    ingested_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    for source in _sources(notification, bucket):
        response = s3.get_object(Bucket=bucket, Key=source.key, VersionId=source.version)
        with closing(response["Body"]) as body:
            if response.get("VersionId") != source.version:
                raise NotificationError("S3 returned an unexpected object version")
            payload = body.read(MAX_BATCH_BYTES + 1)
        for record in parse_batch(payload):
            if record.error is not None:
                counts["rejected"] += 1
                continue
            item = {
                **record.event,
                "event_id": source.event_id(record.line_number),
                "ingested_at": ingested_at,
            }
            try:
                table.put_item(Item=item, ConditionExpression="attribute_not_exists(event_id)")
            except table.meta.client.exceptions.ConditionalCheckFailedException:
                counts["duplicates"] += 1
            else:
                counts["inserted"] += 1
    return counts


def lambda_handler(event, _context):
    """Lambda entry point. Import the runtime SDK only when invoked."""
    import boto3

    with observe("Ingest") as metrics:
        counts = ingest_notification(
            event,
            bucket=os.environ["RAW_LOGS_BUCKET"],
            s3=boto3.client("s3"),
            table=boto3.resource("dynamodb").Table(os.environ["LOG_EVENTS_TABLE"]),
        )
        record_counts(metrics, counts)
    return counts

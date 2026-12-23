"""Rebuild hourly event counts for the bounded late-arrival window."""

import os
from datetime import datetime, timedelta
from uuid import uuid4

_HOUR = timedelta(hours=1)
_GRACE = 2 * _HOUR


def _utc(value: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("expected a UTC timestamp")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _key(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:00:00Z")


def _events(table):
    request = {"ConsistentRead": True, "ProjectionExpression": "#ts, severity, ingested_at",
               "ExpressionAttributeNames": {"#ts": "timestamp"}}
    while True:
        page = table.scan(**request)
        yield from page["Items"]
        if not page.get("LastEvaluatedKey"):
            return
        request["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def aggregate(scheduled_time: str, *, events, summaries) -> dict:
    tick = _utc(scheduled_time).replace(minute=0, second=0, microsecond=0)
    windows = {tick - offset * _HOUR: {} for offset in (3, 2, 1)}
    latest = {
        start: summaries.get_item(Key={"window_start": _key(start)}, ConsistentRead=True)
        .get("Item")
        for start in windows
    }
    for item in _events(events):
        timestamp = _utc(item["timestamp"])
        start = timestamp.replace(minute=0, second=0, microsecond=0)
        if start not in windows:
            continue
        arrival = _utc(item.get("ingested_at", item["timestamp"]))
        if arrival >= start + _HOUR + _GRACE or arrival >= tick:
            continue
        counts = windows[start]
        severity = item["severity"]
        counts[severity] = counts.get(severity, 0) + 1

    for start, counts in windows.items():
        old = latest[start]
        if old is not None and _utc(old["as_of"]) >= tick and old["counts"] == counts:
            continue
        if old is not None and _utc(old["as_of"]) > tick:
            continue
        item = {"window_start": _key(start), "as_of": _key(tick),
                "counts": counts, "total": sum(counts.values()), "revision": uuid4().hex}
        condition = {"ConditionExpression": "attribute_not_exists(window_start)"}
        if old is not None:
            condition = {
                "ConditionExpression": "revision = :previous",
                "ExpressionAttributeValues": {":previous": old["revision"]},
            }
        summaries.put_item(Item=item, **condition)
    return {_key(start): counts for start, counts in windows.items()}


def lambda_handler(event, _context):
    import boto3

    database = boto3.resource("dynamodb")
    return aggregate(event["time"], events=database.Table(os.environ["LOG_EVENTS_TABLE"]),
                     summaries=database.Table(os.environ["LOG_SUMMARIES_TABLE"]))

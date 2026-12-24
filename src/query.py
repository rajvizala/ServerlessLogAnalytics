"""Serve bounded pages of hourly summaries to authorized callers."""

import json
import os
import re
from datetime import datetime, timedelta
from urllib.parse import parse_qsl

_HOUR = timedelta(hours=1)
_SCOPE = "logs:read"
_SEVERITIES = ("DEBUG", "INFO", "WARN", "ERROR", "CRITICAL")
_HOUR_FORMAT = "%Y-%m-%dT%H:00:00Z"


def _response(status: int, data: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(data),
    }


def _hour(value: str) -> datetime:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:00:00Z", value):
        raise ValueError
    return datetime.strptime(value, _HOUR_FORMAT)


def _filters(raw: str):
    if not isinstance(raw, str) or len(raw) > 1024:
        raise ValueError
    pairs = parse_qsl(raw, keep_blank_values=True, strict_parsing=True, max_num_fields=5)
    params = dict(pairs)
    if len(pairs) != len(params) or params.keys() - {"start", "end", "severity", "limit", "offset"}:
        raise ValueError
    start, end = _hour(params["start"]), _hour(params["end"])
    hours = (end - start) // _HOUR
    severity = params.get("severity")
    limit, offset = params.get("limit", "12"), params.get("offset", "0")
    if not all(re.fullmatch(r"0|[1-9][0-9]{0,2}", item) for item in (limit, offset)):
        raise ValueError
    limit, offset = int(limit), int(offset)
    if not (1 <= hours <= 168 and 1 <= limit <= 24 and 0 <= offset < hours):
        raise ValueError
    if severity is not None and severity not in _SEVERITIES:
        raise ValueError
    return start, hours, severity, limit, offset


def query_summaries(event: dict, *, summaries) -> dict:
    """Use API Gateway's trusted JWT context and read only the requested hours."""
    try:
        jwt = event["requestContext"]["authorizer"]["jwt"]
        subject = jwt["claims"]["sub"]
        scopes = jwt.get("scopes")
    except (AttributeError, KeyError, TypeError):
        return _response(401, {"error": "unauthorized"})
    if not isinstance(subject, str) or not subject.strip():
        return _response(401, {"error": "unauthorized"})
    if not isinstance(scopes, list) or _SCOPE not in scopes:
        return _response(403, {"error": "forbidden"})

    try:
        start, hours, severity, limit, offset = _filters(event.get("rawQueryString", ""))
    except (KeyError, ValueError):
        return _response(400, {"error": "invalid query filters"})

    stop = min(hours, offset + limit)
    rows = []
    severities = (severity,) if severity else _SEVERITIES
    for index in range(offset, stop):
        hour = start + index * _HOUR
        key = f"{hour.date().isoformat()}T{hour.hour:02}:00:00Z"
        item = summaries.get_item(
            Key={"window_start": key},
            ConsistentRead=True,
            ProjectionExpression="as_of, #counts",
            ExpressionAttributeNames={"#counts": "counts"},
        ).get("Item")
        if item is None:
            continue
        counts = {name: int(item["counts"].get(name, 0)) for name in severities}
        rows.append({
            "window_start": key,
            "as_of": item["as_of"],
            "counts": counts,
            "total": sum(counts.values()),
        })

    return _response(200, {"items": rows, "next_offset": stop if stop < hours else None})


def lambda_handler(event, _context):
    import boto3

    summaries = boto3.resource("dynamodb").Table(os.environ["LOG_SUMMARIES_TABLE"])
    return query_summaries(event, summaries=summaries)

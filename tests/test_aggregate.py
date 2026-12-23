import copy
import json
import unittest
from pathlib import Path
from unittest.mock import Mock

from src.aggregate import aggregate

WINDOW = "2026-12-23T12:00:00Z"
FIRST = "2026-12-23T13:00:00Z"
FINAL = "2026-12-23T15:00:00Z"


class AggregationTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{"timestamp": WINDOW, "severity": "INFO"}]
        self.stored = {}
        self.events, self.summaries = Mock(), Mock()
        self.events.scan.side_effect = self.scan
        self.summaries.get_item.side_effect = lambda **kw: (
            {"Item": self.stored[kw["Key"]["window_start"]]}
            if kw["Key"]["window_start"] in self.stored else {}
        )
        self.summaries.put_item.side_effect = self.put

    def scan(self, **request):
        self.assertTrue(request["ConsistentRead"])
        if "ExclusiveStartKey" not in request:
            return {"Items": self.rows[:1], "LastEvaluatedKey": {"event_id": "one"}}
        self.assertEqual(request["ExclusiveStartKey"], {"event_id": "one"})
        return {"Items": self.rows[1:]}

    def put(self, *, Item, ConditionExpression, ExpressionAttributeValues=None):
        previous = self.stored.get(Item["window_start"])
        if previous:
            self.assertEqual(ConditionExpression, "revision = :previous")
            self.assertEqual(ExpressionAttributeValues, {":previous": previous["revision"]})
        else:
            self.assertEqual(ConditionExpression, "attribute_not_exists(window_start)")
        self.stored[Item["window_start"]] = Item

    def run_at(self, tick):
        return aggregate(tick, events=self.events, summaries=self.summaries)

    def test_late_records_boundaries_and_replays(self):
        self.rows.extend([
            {"timestamp": "2026-12-23T12:59:59.9Z", "severity": "ERROR",
             "ingested_at": "2026-12-23T14:59:59Z"},
            {"timestamp": WINDOW, "severity": "WARN", "ingested_at": FINAL},
            {"timestamp": FIRST, "severity": "DEBUG"},
        ])
        self.assertEqual(self.run_at(FIRST)[WINDOW], {"INFO": 1})
        result = self.run_at(FINAL)
        self.assertEqual(result[WINDOW], {"INFO": 1, "ERROR": 1})
        self.assertEqual(result[FIRST], {"DEBUG": 1})
        self.assertEqual(self.stored[WINDOW]["total"], 2)
        previous = copy.deepcopy(self.stored[WINDOW])
        writes = self.summaries.put_item.call_count
        self.run_at(FINAL)
        self.assertEqual(self.summaries.put_item.call_count, writes)
        self.run_at(FIRST)
        self.assertEqual(self.stored[WINDOW], previous)
        self.assertNotIn(WINDOW, self.run_at("2026-12-23T16:00:00Z"))

    def test_scan_failure_leaves_summaries_untouched(self):
        self.events.scan.side_effect = RuntimeError("scan unavailable")
        with self.assertRaises(RuntimeError):
            self.run_at(FIRST)
        self.summaries.put_item.assert_not_called()

    def test_schedule_is_disabled_and_invocation_scoped(self):
        path = Path(__file__).resolve().parents[1] / "infra" / "aggregation.json"
        resources = json.loads(path.read_text())["Resources"]
        rule = resources["HourlyAggregation"]["Properties"]
        self.assertEqual(rule["State"], "DISABLED")
        self.assertEqual(rule["ScheduleExpression"], "cron(0 * * * ? *)")
        permission = resources["AllowHourlyAggregation"]["Properties"]
        self.assertEqual(permission["SourceArn"], {"Fn::GetAtt": ["HourlyAggregation", "Arn"]})
        self.assertEqual(permission["FunctionName"], rule["Targets"][0]["Arn"])

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.generate_logs import generate_logs
from src.ingest import lambda_handler
from src.replay import replay_failure


class MonitoringTests(unittest.TestCase):
    def test_failure_success_and_duplicate_metrics(self):
        event = {"Records": [{
            "eventSource": "aws:s3", "eventVersion": "2.1", "eventName": "ObjectCreated:Put",
            "s3": {"bucket": {"name": "example"}, "object": {
                "key": "raw%2Fsynthetic-sensitive-marker.ndjson", "versionId": "v1",
            }},
        }]}
        sdk, table = Mock(), Mock()

        class Duplicate(Exception):
            pass

        table.meta.client.exceptions.ConditionalCheckFailedException = Duplicate
        table.put_item.side_effect = [RuntimeError("synthetic-sensitive-marker"), {}, Duplicate()]
        sdk.resource.return_value.Table.return_value = table
        s3 = sdk.client.return_value
        s3.get_object.side_effect = lambda **kw: {
            "VersionId": kw["VersionId"], "Body": io.BytesIO(generate_logs(1)),
        }
        output = io.StringIO()
        with (
            patch.dict("sys.modules", {"boto3": sdk}),
            patch.dict("os.environ", {"RAW_LOGS_BUCKET": "example", "LOG_EVENTS_TABLE": "log"}),
            redirect_stdout(output),
        ):
            with self.assertRaises(RuntimeError):
                lambda_handler(event, None)
            failure = json.dumps({"version": "1.0", "requestPayload": event})
            replay_failure(failure, bucket="example", s3=s3, table=table)
            replay_failure(failure, bucket="example", s3=s3, table=table)
        self.assertNotIn("synthetic-sensitive-marker", output.getvalue())
        failed, recovered, repeated = map(json.loads, output.getvalue().splitlines())
        self.assertEqual((failed["Operation"], failed["Failed"], failed["Succeeded"]),
                         ("Ingest", 1, 0))
        self.assertNotIn("Inserted", failed)
        self.assertEqual((recovered["Operation"], recovered["Succeeded"], recovered["Inserted"]),
                         ("Replay", 1, 1))
        self.assertEqual((repeated["Inserted"], repeated["Duplicates"]), (0, 1))
        for metric in (failed, recovered, repeated):
            definition, = metric["_aws"]["CloudWatchMetrics"]
            self.assertEqual(definition["Namespace"], "ServerlessLogAnalytics")
            self.assertEqual(definition["Dimensions"], [["Operation"]])
            self.assertIn({"Name": "Duration", "Unit": "Milliseconds"}, definition["Metrics"])
            self.assertGreaterEqual(metric["Duration"], 0)

    def test_alarm_metrics_thresholds_and_actions(self):
        path = Path(__file__).resolve().parents[1] / "infra" / "monitoring.json"
        alarms = json.loads(path.read_text())["Resources"]
        self.assertEqual(set(alarms), {"IngestErrors", "IngestDuration", "DeadLetterBacklog"})
        expected = {
            "IngestErrors": ("AWS/Lambda", "Errors", "FunctionName", "Sum", 1),
            "IngestDuration": ("AWS/Lambda", "Duration", "FunctionName", "Maximum", 10000),
            "DeadLetterBacklog": ("AWS/SQS", "ApproximateNumberOfMessagesVisible",
                                  "QueueName", "Maximum", 1),
        }
        for name, definition in alarms.items():
            self.assertEqual(definition["Type"], "AWS::CloudWatch::Alarm")
            alarm = definition["Properties"]
            dimension, = alarm["Dimensions"]
            self.assertEqual((alarm["Namespace"], alarm["MetricName"], dimension["Name"],
                              alarm["Statistic"], alarm["Threshold"]), expected[name])
            self.assertFalse(alarm["ActionsEnabled"])
            self.assertNotIn("AlarmActions", alarm)
            self.assertEqual(alarm["TreatMissingData"], "notBreaching")
            self.assertEqual(alarm["ComparisonOperator"], "GreaterThanOrEqualToThreshold")

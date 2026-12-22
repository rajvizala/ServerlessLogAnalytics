import io
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from scripts.generate_logs import generate_logs
from src.ingest import NotificationError, ingest_notification
from src.replay import replay_failure


class RecoveryTests(unittest.TestCase):
    def test_partial_write_survives_retries_and_manual_replay(self):
        notification = {"Records": [{
            "eventVersion": "2.1", "eventSource": "aws:s3", "eventName": "ObjectCreated:Put",
            "s3": {"bucket": {"name": "synthetic"}, "object": {
                "key": "raw%2Fbatch.ndjson", "versionId": "immutable-version",
            }},
        }]}
        s3 = Mock()
        s3.get_object.side_effect = lambda **kwargs: {
            "Body": io.BytesIO(generate_logs(3)), "VersionId": kwargs["VersionId"],
        }
        stored = {}
        failing = True

        class Duplicate(Exception):
            pass

        def write(*, Item, ConditionExpression):
            self.assertEqual(ConditionExpression, "attribute_not_exists(event_id)")
            event_id = Item["event_id"]
            if event_id in stored:
                raise Duplicate
            if failing and stored:
                raise RuntimeError("simulated storage outage")
            stored[event_id] = Item

        table = Mock()
        table.meta.client.exceptions = SimpleNamespace(ConditionalCheckFailedException=Duplicate)
        table.put_item.side_effect = write
        dependencies = {"bucket": "synthetic", "s3": s3, "table": table}
        for _ in range(3):
            with self.assertRaisesRegex(RuntimeError, "simulated storage outage"):
                ingest_notification(notification, **dependencies)
            self.assertEqual(len(stored), 1)

        failure = json.dumps({"version": "1.0", "requestPayload": notification})
        failing = False
        self.assertEqual(replay_failure(failure, **dependencies), {
            "inserted": 2, "duplicates": 1, "rejected": 0,
        })
        snapshot = stored.copy()
        self.assertEqual(replay_failure(failure, **dependencies), {
            "inserted": 0, "duplicates": 3, "rejected": 0,
        })
        self.assertEqual(stored, snapshot)
        self.assertEqual(len(stored), 3)

    def test_invalid_failure_record_never_reads_storage(self):
        s3, table = Mock(), Mock()
        for body in ("{", "[]", "{}", '{"version":"1.0","requestPayload":null}'):
            with self.subTest(body=body), self.assertRaises(NotificationError):
                replay_failure(body, bucket="synthetic", s3=s3, table=table)
        s3.get_object.assert_not_called()
        table.put_item.assert_not_called()

    def test_retry_and_queue_configuration(self):
        path = Path(__file__).resolve().parents[1] / "infra" / "ingestion-retry.json"
        resources = json.loads(path.read_text(encoding="utf-8"))["Resources"]
        queue = resources["IngestDeadLetterQueue"]
        self.assertEqual(queue["Type"], "AWS::SQS::Queue")
        self.assertEqual(queue["Properties"], {
            "SqsManagedSseEnabled": True, "MessageRetentionPeriod": 1209600,
        })
        retry = resources["IngestAsyncRetry"]
        self.assertEqual(retry["Type"], "AWS::Lambda::EventInvokeConfig")
        self.assertEqual(retry["DependsOn"], "IngestDeadLetterWritePolicy")
        queue_arn = {"Fn::GetAtt": ["IngestDeadLetterQueue", "Arn"]}
        self.assertEqual(retry["Properties"]["MaximumRetryAttempts"], 2)
        self.assertEqual(retry["Properties"]["MaximumEventAgeInSeconds"], 3600)
        self.assertEqual(retry["Properties"]["DestinationConfig"], {
            "OnFailure": {"Destination": queue_arn},
        })
        policy = resources["IngestDeadLetterWritePolicy"]["Properties"]["PolicyDocument"]
        self.assertEqual(policy["Statement"], [{
            "Effect": "Allow", "Action": "sqs:SendMessage", "Resource": queue_arn,
        }])

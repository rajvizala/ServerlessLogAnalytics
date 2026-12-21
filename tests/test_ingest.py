import io
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from scripts.generate_logs import generate_logs
from src.ingest import NotificationError, ingest_notification
from src.log_batch import MAX_BATCH_BYTES, BatchLimitError


class Duplicate(Exception):
    pass


def notification(version="v1", bucket="example-source", key="raw%2Fone+two%2B.ndjson"):
    return {"Records": [{
        "eventSource": "aws:s3",
        "eventVersion": "2.1",
        "eventName": "ObjectCreated:Put",
        "s3": {"bucket": {"name": bucket}, "object": {"key": key, "versionId": version}},
    }]}


class IngestTests(unittest.TestCase):
    def setUp(self):
        self.items = {}
        self.payload = generate_logs(1) + b"invalid record\n" + generate_logs(1)
        self.s3 = Mock()
        self.s3.get_object.side_effect = self.get_object
        self.table = Mock()
        exceptions = SimpleNamespace(ConditionalCheckFailedException=Duplicate)
        self.table.meta = SimpleNamespace(client=SimpleNamespace(exceptions=exceptions))
        self.table.put_item.side_effect = self.put_item

    def get_object(self, **request):
        self.body = io.BytesIO(self.payload)
        return {"Body": self.body, "VersionId": request["VersionId"]}

    def put_item(self, *, Item, ConditionExpression):
        self.assertEqual(ConditionExpression, "attribute_not_exists(event_id)")
        key = Item["event_id"]
        if key in self.items:
            raise Duplicate
        self.items[key] = Item

    def ingest(self, event):
        return ingest_notification(event, bucket="example-source", s3=self.s3, table=self.table)

    def test_replay_does_not_change_items_or_merge_identical_lines(self):
        event = notification()
        self.assertEqual(self.ingest(event), {"inserted": 2, "duplicates": 0, "rejected": 1})
        snapshot = self.items.copy()
        self.assertEqual(self.ingest(event), {"inserted": 0, "duplicates": 2, "rejected": 1})
        self.assertEqual(self.items, snapshot)
        self.s3.get_object.assert_called_with(
            Bucket="example-source", Key="raw/one two+.ndjson", VersionId="v1"
        )
        self.assertTrue(self.body.closed)
        self.assertEqual({item["message"] for item in self.items.values()}, {"[REDACTED]"})

    def test_new_version_is_a_distinct_upload(self):
        self.ingest(notification())
        self.assertEqual(self.ingest(notification(version="v2"))["inserted"], 2)
        self.assertEqual(len(self.items), 4)

    def test_invalid_source_never_touches_storage(self):
        for event in (
            notification(bucket="foreign"),
            notification(key="untrusted/file"),
            notification(version="null"),
            {"Records": []},
        ):
            with self.subTest(event=event), self.assertRaises(NotificationError):
                self.ingest(event)
        self.s3.get_object.assert_not_called()
        self.table.put_item.assert_not_called()

    def test_version_mismatch_and_oversize_never_write(self):
        body = io.BytesIO(b"")
        self.s3.get_object.side_effect = None
        self.s3.get_object.return_value = {"Body": body, "VersionId": "v2"}
        with self.assertRaises(NotificationError):
            self.ingest(notification())
        self.assertTrue(body.closed)
        self.payload = b"x" * (MAX_BATCH_BYTES + 1)
        self.s3.get_object.side_effect = self.get_object
        with self.assertRaises(BatchLimitError):
            self.ingest(notification())
        self.assertTrue(self.body.closed)
        self.table.put_item.assert_not_called()

    def test_unexpected_write_failure_propagates(self):
        self.table.put_item.side_effect = RuntimeError("simulated write failure")
        with self.assertRaisesRegex(RuntimeError, "simulated write failure"):
            self.ingest(notification())

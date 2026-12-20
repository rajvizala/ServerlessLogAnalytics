import json
import unittest
from pathlib import Path


class StorageTemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        template = Path(__file__).resolve().parents[1] / "infra" / "storage.json"
        cls.resources = json.loads(template.read_text(encoding="utf-8"))["Resources"]

    def test_storage_resource_inventory_and_retention(self):
        self.assertEqual(
            {name: resource["Type"] for name, resource in self.resources.items()},
            {
                "RawLogsBucket": "AWS::S3::Bucket",
                "RawLogsBucketPolicy": "AWS::S3::BucketPolicy",
                "LogEventsTable": "AWS::DynamoDB::Table",
            },
        )
        for name in ("RawLogsBucket", "LogEventsTable"):
            self.assertEqual(self.resources[name]["DeletionPolicy"], "Retain")
            self.assertEqual(self.resources[name]["UpdateReplacePolicy"], "Retain")

    def test_bucket_blocks_public_access_and_disables_acls(self):
        bucket = self.resources["RawLogsBucket"]["Properties"]
        self.assertEqual(bucket["PublicAccessBlockConfiguration"], {
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        })
        self.assertEqual(bucket["OwnershipControls"], {
            "Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}],
        })
        self.assertNotIn("AccessControl", bucket)
        self.assertEqual(bucket["VersioningConfiguration"], {"Status": "Enabled"})
        self.assertEqual(bucket["BucketEncryption"], {
            "ServerSideEncryptionConfiguration": [
                {"ServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}},
            ],
        })

    def test_bucket_policy_denies_cleartext_without_granting_access(self):
        policy = self.resources["RawLogsBucketPolicy"]["Properties"]
        self.assertEqual(policy["Bucket"], {"Ref": "RawLogsBucket"})
        self.assertEqual(policy["PolicyDocument"]["Statement"], [{
            "Sid": "DenyInsecureTransport",
            "Effect": "Deny",
            "Principal": "*",
            "Action": "s3:*",
            "Resource": [
                {"Fn::GetAtt": ["RawLogsBucket", "Arn"]},
                {"Fn::Sub": "${RawLogsBucket.Arn}/*"},
            ],
            "Condition": {"Bool": {"aws:SecureTransport": "false"}},
        }])

    def test_table_encryption_key_and_no_resource_grants(self):
        table = self.resources["LogEventsTable"]["Properties"]
        self.assertEqual(table["SSESpecification"], {"SSEEnabled": True, "SSEType": "KMS"})
        self.assertNotIn("ResourcePolicy", table)
        self.assertEqual(table["AttributeDefinitions"], [
            {"AttributeName": "event_id", "AttributeType": "S"},
        ])
        self.assertEqual(table["KeySchema"], [{"AttributeName": "event_id", "KeyType": "HASH"}])

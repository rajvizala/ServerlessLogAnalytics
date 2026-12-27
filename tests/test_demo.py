import json
import unittest
from collections import Counter
from pathlib import Path

from scripts.export_demo import export

ROOT = Path(__file__).resolve().parents[1]


class DemoTests(unittest.TestCase):
    def test_export_and_replay_identity(self):
        data = (ROOT / "demo/sample.js").read_text()
        self.assertEqual(data, export())
        sample = json.loads(data.removeprefix("const sample = ").removesuffix(";\n"))
        accepted = {row["id"] for row in sample["accepted"]}
        self.assertEqual(len(accepted), 67)
        for _ in range(3):
            accepted.add(sample["repair"]["id"])
            self.assertEqual(len(accepted), 68)
        self.assertNotIn("email", data)
        self.assertNotIn("message", data)

    def test_inventory_and_grants(self):
        resources = []
        for path in (ROOT / "infra").glob("*.json"):
            resources.extend(json.loads(path.read_text())["Resources"].values())
        self.assertEqual(len(resources), 19)
        types = Counter(resource["Type"] for resource in resources)
        self.assertEqual(types["AWS::DynamoDB::Table"], 2)
        self.assertEqual(types["AWS::Lambda::Permission"], 2)
        self.assertEqual(types["AWS::IAM::Policy"], 2)
        grants = {}
        for resource in resources:
            props = resource["Properties"]
            if resource["Type"] == "AWS::IAM::Policy":
                statement, = props["PolicyDocument"]["Statement"]
                self.assertEqual(statement["Effect"], "Allow")
                grants[statement["Action"]] = statement["Resource"]
            if resource["Type"] == "AWS::Lambda::Permission":
                self.assertEqual(props["SourceAccount"], {"Ref": "AWS::AccountId"})
                self.assertIn("SourceArn", props)
                self.assertEqual(props["Action"], "lambda:InvokeFunction")
        self.assertEqual(grants, {
            "sqs:SendMessage": {"Fn::GetAtt": ["IngestDeadLetterQueue", "Arn"]},
            "dynamodb:GetItem": {"Ref": "SummariesTableArn"},
        })

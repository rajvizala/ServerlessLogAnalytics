import json
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

from src.query import query_summaries

START = "2026-12-24T09:00:00Z"
MIDDLE = "2026-12-24T10:00:00Z"
END = "2026-12-24T12:00:00Z"
FILTERS = f"start={START}&end={END}"


def request(filters=FILTERS, scopes=None):
    return {
        "rawQueryString": filters,
        "requestContext": {"authorizer": {"jwt": {
            "claims": {"sub": "synthetic-reader"},
            "scopes": ["logs:read"] if scopes is None else scopes,
        }}},
    }


class QueryTests(unittest.TestCase):
    def setUp(self):
        self.table = Mock()

    def query(self, event, status):
        response = query_summaries(event, summaries=self.table)
        self.assertEqual(response["statusCode"], status)
        self.assertEqual(response["headers"]["cache-control"], "no-store")
        return json.loads(response["body"])

    def test_authorization_precedes_database_reads(self):
        self.query({"headers": {"authorization": "Bearer placeholder"}}, 401)
        self.query(request(scopes=["logs:write"]), 403)
        self.query(request(scopes="logs:read"), 403)
        self.table.get_item.assert_not_called()

    def test_invalid_filters_never_read(self):
        for query in (
            "", f"start={START}&end={START}", f"start={START}&end=2027-01-02T00:00:00Z",
            f"{FILTERS}&severity=warning", f"{FILTERS}&limit=25", f"{FILTERS}&offset=3",
            f"{FILTERS}&severity=INFO&severity=ERROR", f"{FILTERS}&extra=1",
            f"start=2026-02-30T00:00:00Z&end={END}", f"{FILTERS}&limit=0",
        ):
            with self.subTest(query=query):
                self.assertEqual(self.query(request(query), 400), {"error": "invalid query filters"})
        self.table.get_item.assert_not_called()

    def test_pagination_retains_order_and_can_cross_a_missing_hour(self):
        self.table.get_item.side_effect = [
            {"Item": {"as_of": MIDDLE, "counts": {"INFO": Decimal(2), "ERROR": Decimal(1)},
                      "revision": "internal"}},
            {},
            {"Item": {"as_of": END, "counts": {"ERROR": Decimal(4)}}},
        ]
        filters = f"{FILTERS}&severity=ERROR&limit=1"
        first = self.query(request(filters), 200)
        self.assertEqual(first, {"items": [{
            "window_start": START, "as_of": MIDDLE, "counts": {"ERROR": 1}, "total": 1,
        }], "next_offset": 1})
        second = self.query(request(f"{filters}&offset={first['next_offset']}"), 200)
        self.assertEqual(second, {"items": [], "next_offset": 2})
        third = self.query(request(f"{filters}&offset={second['next_offset']}"), 200)
        self.assertEqual(third["items"][0]["total"], 4)
        self.assertIsNone(third["next_offset"])
        self.assertEqual([call.kwargs["Key"]["window_start"]
                          for call in self.table.get_item.call_args_list],
                         [START, MIDDLE, "2026-12-24T11:00:00Z"])

    def test_api_route_requires_jwt_scope_and_read_only_role(self):
        path = Path(__file__).resolve().parents[1] / "infra" / "query.json"
        resources = json.loads(path.read_text())["Resources"]
        routes = [item["Properties"] for item in resources.values()
                  if item["Type"] == "AWS::ApiGatewayV2::Route"]
        self.assertEqual(len(routes), 1)
        self.assertEqual(routes[0]["RouteKey"], "GET /summaries")
        self.assertEqual(routes[0]["AuthorizationType"], "JWT")
        self.assertEqual(routes[0]["AuthorizationScopes"], ["logs:read"])
        policy = resources["SummaryReadPolicy"]["Properties"]["PolicyDocument"]
        self.assertEqual(policy["Statement"], [{
            "Effect": "Allow", "Action": "dynamodb:GetItem",
            "Resource": {"Ref": "SummariesTableArn"},
        }])

# Query hourly summaries

`GET /summaries` requires a token from the configured issuer and audience with the `logs:read` scope. API Gateway validates the token and supplies authorization context. The Lambda checks that context and assumes direct invocation is limited to trusted principals. This scope grants access to all synthetic summaries in the configured table.

| Parameter | Rule |
| --- | --- |
| `start`, `end` | Required UTC hour boundaries in `YYYY-MM-DDTHH:00:00Z` form. Start is inclusive, end exclusive. The range is one to 168 hours. |
| `severity` | Optional exact severity from the v1 schema. |
| `limit` | Hours inspected per page, from 1 to 24. Defaults to 12. |
| `offset` | Zero-based hour offset. Defaults to 0. Use the response's `next_offset` with the same filters. |

Pages are ordered by hour. Missing summaries are omitted, so an empty page can still have a continuation. Stop when `next_offset` is null. Each row contains its window start, aggregation timestamp, counts and total for the selected severities. Pages can see changes from concurrent aggregation. Raw events and internal revisions are excluded.

[The query template](../infra/query.json) defines the scoped route, authorizer and read policy for an existing Lambda using `src.query.lambda_handler`. Configure the function's `LOG_SUMMARIES_TABLE` and supply its dedicated role and the matching table ARN. The authorizer and DynamoDB access were checked offline using static assertions and mocks.

# Serverless Log Analytics

**Status — design brief.** This independent AWS learning project is planned for phase two. There is no deployed service, cloud infrastructure or runnable implementation yet. All examples will use synthetic application logs.

## The question

Can a small team trace a failed log upload, replay it safely and query the corrected totals without maintaining a server?

The first demonstration will follow one batch from upload to a time-window summary. A second delivery of the same batch should leave the totals unchanged.

## Proposed design

1. Store encrypted test batches in a private S3 bucket. Trigger Lambda to validate records and remove sensitive fields.
2. Write normalized events to DynamoDB with stable identifiers. Route processing failures to an SQS queue for inspection and controlled replay.
3. Use EventBridge to schedule aggregation. Serve bounded, paginated queries through an authenticated API Gateway endpoint.
4. Monitor errors, queue depth and processing time in CloudWatch. Document an optional SNS alarm destination and keep notifications disabled by default.

## What the first release must demonstrate

| Scenario | Evidence to publish |
| --- | --- |
| The same upload arrives twice | A repeatable test shows one logical event and unchanged totals. |
| A record fails validation | A synthetic example reaches the failure path, can be corrected and succeeds on replay without exposing raw sensitive fields. |
| Events arrive late | Tests document window boundaries and show how reruns correct affected totals. |
| A caller lacks permission | Access tests reject the request. Infrastructure checks verify private storage and narrowly scoped roles. |
| An operator needs to recover or stop the service | A runbook covers alarms, replay, retention, a region-specific cost estimate and resource cleanup. |

The implementation will distinguish offline tests from checks actually run in an AWS sandbox. Performance and cost figures will include their workload and assumptions. No employer code, customer data or internal infrastructure is part of this project.

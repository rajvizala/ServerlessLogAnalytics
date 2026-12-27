# Synthetic workload and cleanup

## Cost assumptions

Opening the static demo makes zero AWS requests. For a separate US East (N. Virginia) sizing exercise, assume 30 days, 100 uploads per day with 10 records each, 20 single-page queries per day and an hourly aggregation job. That gives 3,000 uploads, 30,000 event writes, 600 API calls and 720 aggregation runs before retries. At 1 KiB per stored event, the table ends the month near 29 MiB. Repeated full scans as the table grows would process roughly 10.8 million event rows in the first month. Retained history increases subsequent scan costs.

For a monitoring subtotal, assume all six metrics for both operations are emitted every hour, three standard alarms and no free-tier discounts. At $0.30 per metric-month and $0.10 per alarm-month the estimate is $3.90 per month. Sparse replay activity can reduce metric charges. This subtotal excludes log ingestion and storage, compute, requests, keys, data transfer, retries and retained data. Reprice the workload with current regional rates before budgeting. [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/) · [AWS Pricing Calculator](https://calculator.aws/)

## Inventory and access review

The five templates declare 19 resources.

| Template | Resources | Access boundary |
| --- | --- | --- |
| Storage | Bucket, bucket policy and events table | Public access blocked, insecure S3 transport denied |
| Ingestion retry | Queue, IAM policy and invocation configuration | SendMessage to the failure queue |
| Aggregation | Summary table, disabled rule and invocation permission | Invocation scoped to the account and rule |
| Query | HTTP API, authorizer, integration, route, stage, invocation permission and IAM policy | JWT read scope, route-specific invocation and GetItem on the supplied table ARN |
| Monitoring | Three alarms | Actions disabled |

The templates depend on external functions and roles. Verify that the supplied ARN resolves to the summary table and that role names identify dedicated roles. Ingestion needs GetObjectVersion under raw/ and PutItem on the events table. Aggregation needs Scan on events and GetItem and PutItem on summaries. Limit log writes to the corresponding log groups and queue receive and delete to recovery operators. Effective role permissions, inherited grants and deployed policies remain untested.

## Retention and teardown

The queue retains messages for 14 days. S3 versions and both tables have no automatic expiry in these templates. Their retention policies preserve data on replacement and deletion. Log retention depends on the external function log groups. For a short exercise, plan to remove synthetic records, old object versions and dedicated logs after recovery checks conclude.

1. Confirm account, region, stack IDs and ownership. Stop producers, disable the aggregation trigger and suspend API traffic and ingestion notifications.
2. Finish or preserve authorized recovery work before removing the queue. Verify no in-flight retries remain.
3. Remove the query, monitoring, retry and aggregation stacks and then the storage stack. Verify retained bucket restrictions after the stack-managed policy is removed.
4. Inventory retained tables, object versions, delete markers, unfinished multipart uploads and dedicated logs. With explicit cleanup approval, remove only exercise-owned data and retained resources. Check for replacements left from earlier updates.
5. Review remaining charges and grants. Shared roles, issuer configuration and external functions require separate ownership checks.

## Reproduce the example

Run `python -m scripts.export_demo` at the repository root to regenerate the sanitized export. Open `demo/index.html` locally. The static dashboard models a validation failure in line 68. The correction uses a separate one-line repair object, so accepted lines are never copied into a new version. Every replay reuses that repair ID. The batch goes from 67 to 68 records and stays at 68. The sample covers two UTC hours and has no connection to AWS. With Python Playwright and Chromium available, run `python scripts/check_dashboard.py` for the interaction checks.

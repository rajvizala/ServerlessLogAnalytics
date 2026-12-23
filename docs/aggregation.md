# Hourly aggregation

`src.aggregate.lambda_handler` consumes the EventBridge event's UTC `time`. It floors it to the hour and rebuilds the three preceding closed hourly windows. Each window includes its start and excludes its end. The first result is provisional. An event can contribute if its ingestion time is strictly before both the scheduled hour and the window end plus two hours. The run at the two-hour deadline publishes the final count. Older arrivals stay in the event table and require a separately designed backfill to adjust finalized summaries.

Ingestion records a server-side timestamp when processing starts. The first successful conditional write preserves it across replays. Existing rows without this field use event time as a compatibility fallback, since their arrival time cannot be reconstructed.

The job scans all event pages with consistent reads, suited to a small synthetic workload. DynamoDB scans do not provide snapshot isolation across pages. The job replaces counts instead of incrementing them. Conditional revisions prevent overlapping jobs from silently overwriting each other. Conflicts surface for retry. A repeat with the same inputs leaves summary rows unchanged, and older invocations cannot supersede newer summaries.

[The aggregation template](../infra/aggregation.json) defines the encrypted summary table and a disabled hourly EventBridge rule scoped to a supplied function. Set the function's `LOG_EVENTS_TABLE` and `LOG_SUMMARIES_TABLE` to the respective table names. Its execution role needs `dynamodb:Scan` on the events table and `dynamodb:GetItem` and `dynamodb:PutItem` on the summaries table. Scheduling and AWS permissions were checked as declarations only.

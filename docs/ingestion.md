# Versioned S3 ingestion

The Lambda entry point is `src.ingest.lambda_handler`. It takes the source bucket and destination table names from `RAW_LOGS_BUCKET` and `LOG_EVENTS_TABLE`. The handler accepts S3 v2 object-created notifications for the configured bucket and the `raw/` prefix. It requires an immutable object version, decodes the notification's form-encoded key and reads that exact version.

The event ID is a SHA-256 digest of the JSON array containing bucket, decoded key, object version and physical line number. Repeated delivery of a version targets the same keys. A new object version is a distinct upload. DynamoDB conditionally inserts on absence of the partition key, so a duplicate cannot overwrite a previously stored row. Identical lines in one object remain separate events.

Valid rows are redacted before writing. The result reports insertions, duplicates and malformed lines. Storage failures and batch limit errors propagate for retry. Per-line schema rejections remain counted outcomes. Replaying the same immutable object repeats those rejections.

## Retry and replay

[The retry template](../infra/ingestion-retry.json) attaches to an existing ingest function and its dedicated execution role. It configures two asynchronous retries for function errors, a one-hour maximum event age and an encrypted SQS on-failure destination with 14-day retention. The execution role receives permission to send only to that queue. For example, a storage outage can leave some rows committed before the invocation fails.

The queue contains Lambda invocation records, including original notification metadata such as bucket, key and version. Use synthetic object names and keep queue reads restricted to authorized recovery operators. Read an authorized failure message and pass its SQS body to `src.replay.replay_failure` with the same bucket and storage clients as ingestion. Acknowledge the message only after reviewing a successful replay result. Replay reads the exact original version and conditionally inserts only missing rows. A corrected upload is a different version and needs separate handling of any rows already accepted from the original version.

The offline suite uses fake S3 streams and a conditional-write test double. Lambda invocation permissions, version-scoped S3 access, notification wiring and actual DynamoDB behavior require separate cloud verification. No AWS resources are provisioned here.

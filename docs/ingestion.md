# Versioned S3 ingestion

The Lambda entry point is `src.ingest.lambda_handler`. It takes the source bucket and destination table names from `RAW_LOGS_BUCKET` and `LOG_EVENTS_TABLE`. The handler accepts S3 v2 object-created notifications for the configured bucket and the `raw/` prefix. It requires an immutable object version, decodes the notification's form-encoded key and reads that exact version.

The event ID is a SHA-256 digest of the JSON array containing bucket, decoded key, object version and physical line number. Repeated delivery of a version targets the same keys. A new object version is a distinct upload. DynamoDB conditionally inserts on absence of the partition key, so a duplicate cannot overwrite a previously stored row. Identical lines in one object remain separate events.

Valid rows are redacted before writing. The result reports insertions, duplicates and malformed lines. Storage failures and batch limit errors propagate for retry. Per-line rejection counts currently provide the only failure outcome for malformed rows. Durable failure routing and correction are separate work.

The offline suite uses fake S3 streams and a conditional-write test double. Lambda invocation permissions, version-scoped S3 access, notification wiring and actual DynamoDB behavior require separate cloud verification. No AWS resources are provisioned here.

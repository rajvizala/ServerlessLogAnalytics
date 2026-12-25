# Observe ingestion and replay

Ingestion and replay emit CloudWatch Embedded Metric Format JSON to standard output. The only dimension is the operation, either `Ingest` or `Replay`. Both report success, failure and duration. Completed calls also report inserted, duplicate and rejected records. Failed calls can leave partial writes, so they omit row counters. Metric documents omit raw records, object identifiers and exception details. A replay outside Lambda emits the same JSON locally.

[The monitoring template](../infra/monitoring.json) defines these alarms against native metrics for the configured ingestion function and failure queue.

| Alarm | Five-minute condition |
| --- | --- |
| Ingest errors | At least one Lambda error |
| Ingest duration | At least one invocation of 10 seconds or longer |
| Dead-letter backlog | At least one visible queue message |

Alarm actions are disabled. Missing data is evaluated as non-breaching, so a quiet queue or function does not establish end-to-end health. An authorized operator can inspect a queued failure, replay the original version and acknowledge it after reviewing the result. A replay success alone does not remove a queue message.

The offline tests simulate a write failure, successful replay and duplicate replay. CloudWatch extraction, alarm transitions and AWS delivery were not exercised.

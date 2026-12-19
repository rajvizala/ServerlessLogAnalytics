# Synthetic log batches

From the repository root, run `python -m scripts.generate_logs --count 5` to reproduce [the synthetic batch](../fixtures/synthetic-logs.ndjson). The five scenarios cycle deterministically across severities. The generator uses reserved `example.invalid` email addresses and fictional identifiers.

`src.log_batch.parse_batch` accepts UTF-8 newline-delimited JSON as bytes. It accepts LF or CRLF and an optional final newline. Batch limits are 1 MiB and 1–1,000 physical records. An out-of-bounds batch raises `BatchLimitError` before record processing. Each line has a 16 KiB limit, measured before decoding and excluding LF. Blank lines count as malformed records.

Each result preserves the one-based physical line number. A valid record yields a redacted event. A malformed record yields a stable error code and leaves subsequent lines eligible for processing. The parser rejects duplicate keys at any nesting level, non-JSON numeric constants, invalid UTF-8, invalid JSON and events outside the [v1 schema](event-schema.md). Returned errors omit record contents.

Redaction replaces the entire free-text message and discards all attributes except `operation` when it is one of `checkout`, `healthcheck` or `inventory`. Timestamp, severity, schema version and the schema-valid service slug remain available for analysis. Producers must use service slugs for application names and keep identifiers and secrets out of them. The caller is responsible for provenance and limiting reads before passing bytes to the parser.

# Application log event v1

Each record is a UTF-8 JSON object. All fields except `attributes` are required. Reject unknown top-level fields and unsupported versions. See the [synthetic event](../fixtures/event-v1.json).

| Field | Accepted value |
| --- | --- |
| `schema_version` | Integer `1` |
| `timestamp` | UTC event time in `YYYY-MM-DDTHH:MM:SS[.ffffff]Z` form. The fractional part may have one to six digits. Calendar dates and clock times must be valid. |
| `severity` | One of `DEBUG`, `INFO`, `WARN`, `ERROR`, `CRITICAL` |
| `service` | One to 63 lowercase ASCII letters, digits or hyphens, starting with a letter |
| `message` | One to 1,024 printable Unicode characters, with at least one non-whitespace character |
| `attributes` | Optional object with up to 16 entries. Keys and values follow the same text rules as the message, with limits of 64 and 256 characters respectively. |

The validator accepts an already decoded record and raises `EventValidationError` on failure. It leaves the input unchanged. The batch decoder must reject duplicate JSON keys before conversion to a Python dictionary and enforce byte limits before decoding.

## Trust boundaries

- **Producer to raw storage.** Treat uploaded objects and all producer-supplied fields as untrusted. Restrict writes to authorized producers and authorized prefixes. An event's `service` identifies a claimed source for analysis. Use authenticated transport or storage identity for access decisions.
- **Raw storage to ingestion.** Check the notification and object provenance before processing. Bound the batch size and record count, parse strictly, validate the shape, and redact before writing downstream. Treat approved source metadata as the input to deterministic identity. Event time describes when the producer says the action happened. Derive arrival time independently for late-event handling.
- **Ingestion to storage and failure handling.** Restrict raw reads and normalized writes to their intended roles. Keep raw fields out of diagnostics. Failure messages can carry a reason code and an opaque source reference under restricted access. Replayed input goes through the same validation and redaction, with the same identity rules.
- **Storage to query and demo.** Authenticate and authorize every query and validate filter and pagination inputs at the API boundary. Return only authorized, redacted records or aggregates. The public demo reads synthetic data exclusively.

These are design requirements for later milestones. The v1 validator enforces record shape and text constraints. Access controls, redaction and replay are separate pipeline work.

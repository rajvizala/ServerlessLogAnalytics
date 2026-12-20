# Storage infrastructure

[infra/storage.json](../infra/storage.json) defines the storage layer in CloudFormation. The offline suite reads the template as JSON and checks its resource inventory, encryption and access controls.

- **RawLogsBucket** uses SSE-S3 default encryption, blocks public access, disables ACLs and keeps object versions so ingestion can identify a specific upload. Its bucket policy denies insecure transport on both the bucket and its objects.
- **LogEventsTable** uses the DynamoDB AWS managed KMS key and on-demand billing. The string partition key, `event_id`, supports conditional insertion by the ingestion code. The template has no table resource policy or IAM grants. Access requires separately authorized IAM identities.
- **Deletion and replacement** retain both data resources. The bucket policy is a separate resource and may be removed with a stack. If the stack is ever created in a separate authorized exercise, account for retained objects and table data during cleanup.

CloudFormation and effective permissions in an AWS account have yet to be verified. The tests evaluate the declarations offline.

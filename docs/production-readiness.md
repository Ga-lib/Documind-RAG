# DocuMind production-readiness plan

## Current baseline

DocuMind has per-user accounts, documents and vectors in Postgres with pgvector, usage limits, FastEmbed embeddings, Groq generation, and a browser interface. It is a portfolio app, not yet a multi-customer SaaS.

## Completed in the production-foundation change

- Deployment environment variables now override YAML defaults for model selection, embedding, retrieval, chunking, upload, storage, and logging settings.
- Question payloads are limited to 4,000 characters and source filenames to 255 characters.
- Added tests for configuration precedence and request bounds.

## Required before accepting business customers

1. **Identity:** Email verification, password reset, and organization accounts.
2. **Abuse and cost controls:** Token budgets and concurrency limits on top of the current per-user limits.
3. **Document safety:** Add malware scanning, robust PDF parsing limits, encrypted storage, retention/deletion workflows, and clear handling for scanned PDFs/OCR.
4. **RAG quality:** Add a repeatable evaluation dataset measuring retrieval recall, answer faithfulness, citation correctness, and abstention on unsupported questions.
5. **Operations:** Add readiness checks, structured request IDs, error monitoring, backups, restore tests, alerting, and deployment rollback procedures.
6. **Business operations:** Add plans/billing, usage dashboards, customer support workflows, terms/privacy disclosures, and audit logs before charging customers.

## Infrastructure prerequisites

- A Postgres database with pgvector, with its connection string set only as a protected environment variable.
- A persistent production deployment and a backup/restore policy.

Do not describe the service as production-ready until tenant isolation, persistence, security, recovery, and RAG evaluation have passed explicit tests.
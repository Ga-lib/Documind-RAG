# DocuMind RAG

DocuMind RAG is a PDF question-answering application. Users sign in, upload PDFs, and ask questions grounded in retrieved document passages with source citations.

## Production architecture

- **Frontend:** lightweight responsive browser UI served by FastAPI
- **API:** FastAPI with authenticated document and question-answering routes
- **Authentication:** email and password accounts; API requests carry a revocable session token
- **Documents and vectors:** Postgres with pgvector (the live app uses Neon's free plan, which sleeps when idle and wakes on the next request)
- **Embeddings:** FastEmbed / ONNX Runtime to keep the service's memory footprint small
- **Generation:** Groq API (configured through `GROQ_MODEL`)

Document and chunk queries are scoped to the authenticated user. Vector search only returns chunks belonging to that user. The PDF itself is not kept after its text is indexed.

## Features

- Email sign-up, sign-in, and sign-out
- PDF upload with a configurable size limit (20 MB by default)
- PDF validation, text extraction, chunking, and embedding
- Private per-user documents
- Per-user document and daily question limits
- Duplicate filename and content detection per user
- Document listing and deletion using stable document UUIDs
- RAG question answering with source citations
- Optional restriction of a question to one document using its UUID
- Docker deployment and health endpoint

Scanned PDFs that contain only page images are not OCR-processed.

## Required services and configuration

Create a Postgres database with the pgvector extension available, and a Groq API key. The app creates its own tables on first use.

Set these environment variables in the deployment environment:

| Variable | Required | Purpose |
|---|---|---|
| `GROQ_API_KEY` | Yes | Groq API access |
| `DATABASE_URL` | Yes | Postgres connection string (secret) |
| `ENVIRONMENT` | Recommended | Set to `production` |
| `GROQ_MODEL` | No | Generation model; defaults to `openai/gpt-oss-120b` |
| `MAX_FILE_SIZE_MB` | No | Upload limit; defaults to `20` |
| `TOP_K` | No | Default retrieval count; defaults to `4` |
| `LOG_LEVEL` | No | Application log level; defaults to `INFO` |
| `LOG_FORMAT` | No | `json` or `text`; defaults to `json` |
| `MAX_DOCUMENTS_PER_USER` | No | Defaults to `20` |
| `MAX_QUESTIONS_PER_DAY` | No | Per user; defaults to `100` |

Never commit the connection string or API key. The browser receives neither.

## Run locally

1. Install Python 3.12 and create a virtual environment.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Create a `.env` file with the required values:
   ```dotenv
   GROQ_API_KEY=your_groq_api_key
   DATABASE_URL=postgresql://user:password@host/dbname?sslmode=require
   ENVIRONMENT=development
   ```
4. Start the application:
   ```bash
   uvicorn app.main:app --reload
   ```
5. Open http://localhost:8000.

## API overview

Protected endpoints require:

```http
Authorization: Bearer <access_token from /auth/login>
```

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Application health check |
| `POST` | `/auth/signup`, `/auth/login` | Return a session token |
| `POST` | `/auth/logout` | End the session |
| `GET` | `/auth/me` | The signed-in user |
| `POST` | `/upload` | Upload and index a PDF as multipart field `file` |
| `GET` | `/documents` | List the signed-in user's ready documents |
| `DELETE` | `/documents/{document_id}` | Delete a document by UUID |
| `POST` | `/ask` | Ask a question about the user's indexed documents |

Example question request:

```json
{
  "question": "What are the main findings?",
  "top_k": 4,
  "source_document_id": "optional-document-uuid"
}
```

The `source_document_id` field is optional. When supplied, retrieval is restricted to that document. Document IDs are returned by `GET /documents`.

Interactive API documentation is available at `/docs` when enabled by the deployment.

## Deployment

The repository includes a Dockerfile and is configured for deployment as a Render web service. Configure the environment variables above, and use `/health` as the health-check path.

The current hosted instance is:

https://documind-rag-vled.onrender.com

## Security notes and known limitations

- Passwords are hashed with scrypt. Only digests of session tokens are stored.
- Ownership is enforced in every document and search query.
- Failed logins, new accounts, documents and daily questions are limited.
- Email addresses are not verified and there is no password reset, because the app sends no email.
- Billing and an administrative console are not implemented.
- OCR for scanned/image-only PDFs is not implemented.
- RAG quality still needs evaluation against a representative question-and-answer dataset.
- The current Render service uses the free plan; cold starts and resource limits may affect response time.

## Tests

Install the development dependencies and run:

```bash
pip install -r requirements-dev.txt
pytest
```

The account and document tests need a disposable Postgres database with pgvector. They empty its tables, so never point them at a real one:

```bash
TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/documind pytest
```

## License

MIT.

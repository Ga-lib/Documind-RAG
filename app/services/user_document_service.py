"""PDF ingestion and lifecycle for one user, backed by Postgres and pgvector."""
import uuid
from pathlib import Path

import psycopg

from app.config.settings import settings
from app.database import connect
from app.rag.chunking.chunker import get_chunker
from app.rag.embeddings.embedder import Embedder
from app.rag.loader.pdf_loader import PDFLoader
from app.utils.hashing import hash_file


class UserDocumentService:
    def __init__(self, user_id):
        self.user_id = user_id

    def _reject_if_not_allowed(self, filename: str, digest: str) -> None:
        with connect() as conn:
            existing = conn.execute(
                "select filename, content_hash from documents where owner_id = %s",
                (self.user_id,),
            ).fetchall()
        if any(row["filename"] == filename for row in existing):
            raise ValueError(
                "A document with this filename already exists. Rename the PDF and retry."
            )
        if any(row["content_hash"] == digest for row in existing):
            raise ValueError("This PDF has already been uploaded.")
        if len(existing) >= settings.max_documents_per_user:
            raise ValueError(
                f"You can keep up to {settings.max_documents_per_user} documents. Delete one first."
            )

    def upload_and_index(self, file_path, filename: str) -> int:
        path = Path(file_path)
        digest = hash_file(path)
        self._reject_if_not_allowed(filename, digest)

        chunks = get_chunker().split(PDFLoader().load(path).full_text, filename)
        if not chunks:
            raise ValueError("No readable text was found in this PDF.")
        # Load the ONNX model only for ingestion, not document listing/deletion.
        vectors = Embedder().embed_texts([chunk.text for chunk in chunks])

        # One transaction: a failed upload leaves nothing behind.
        document_id = uuid.uuid4()
        try:
            with connect() as conn:
                conn.execute(
                    "insert into documents (id, owner_id, filename, content_hash)"
                    " values (%s, %s, %s, %s)",
                    (document_id, self.user_id, filename, digest),
                )
                with conn.cursor() as cursor:
                    cursor.executemany(
                        "insert into chunks (document_id, chunk_index, content, embedding)"
                        " values (%s, %s, %s, %s::vector)",
                        [
                            # Postgres text cannot hold NUL, which some PDFs contain.
                            (document_id, chunk.chunk_index, chunk.text.replace("\x00", ""), str(vector))
                            for chunk, vector in zip(chunks, vectors, strict=True)
                        ],
                    )
        except psycopg.errors.UniqueViolation as exc:
            raise ValueError("This PDF has already been uploaded.") from exc
        return len(chunks)

    def list_documents(self) -> list[dict]:
        with connect() as conn:
            return conn.execute(
                "select id::text, filename from documents where owner_id = %s"
                " order by created_at desc",
                (self.user_id,),
            ).fetchall()

    def delete_document(self, document_id: str) -> None:
        with connect() as conn:
            deleted = conn.execute(
                "delete from documents where id::text = %s and owner_id = %s returning id",
                (document_id, self.user_id),
            ).fetchone()
        if not deleted:
            raise KeyError(document_id)

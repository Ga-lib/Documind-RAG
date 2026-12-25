"""User-scoped vector search and grounded answer generation."""
from fastapi import HTTPException

from app.config.settings import settings
from app.database import connect, hit_limit
from app.models.schemas import SourceCitation
from app.rag.embeddings.embedder import Embedder
from app.rag.generator.generator import Generator
from app.vectorstore.chroma_store import StoredChunk


class UserQAService:
    def __init__(self, user_id):
        self.user_id = user_id

    def _search(self, vector: list[float], limit: int, document_id: str | None) -> list[StoredChunk]:
        with connect() as conn:
            rows = conn.execute(
                "select d.filename, c.document_id, c.chunk_index, c.content,"
                "  c.embedding <=> %(vector)s::vector as distance"
                " from chunks c join documents d on d.id = c.document_id"
                " where d.owner_id = %(owner)s"
                "  and (%(document)s::text is null or d.id::text = %(document)s)"
                " order by distance limit %(limit)s",
                {"vector": str(vector), "owner": self.user_id, "document": document_id, "limit": limit},
            ).fetchall()
        return [
            StoredChunk(
                id=f"{row['document_id']}::{row['chunk_index']}",
                text=row["content"],
                metadata={"source_filename": row["filename"], "chunk_index": row["chunk_index"]},
                distance=row["distance"],
            )
            for row in rows
        ]

    def ask(self, question: str, top_k: int | None = None, source_document_id: str | None = None):
        with connect() as conn:
            if hit_limit(conn, f"ask:{self.user_id}", settings.max_questions_per_day, 24 * 60 * 60):
                raise HTTPException(429, "You reached today's question limit. Please try again tomorrow.")
        vector = Embedder().embed_query(question)
        chunks = self._search(vector, top_k or settings.top_k, source_document_id)
        if not chunks:
            return "I could not find relevant information in your indexed documents.", []
        result = Generator().generate(question, chunks)
        return result.answer, [
            SourceCitation(
                source_number=number,
                filename=chunk.metadata["source_filename"],
                chunk_index=chunk.metadata["chunk_index"],
                text_snippet=chunk.text[:200],
                distance=chunk.distance,
            )
            for number, chunk in enumerate(result.sources, 1)
        ]

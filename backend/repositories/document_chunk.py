import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.document_chunk import DocumentChunk
from repositories.base import BaseRepository


class DocumentChunkRepository(BaseRepository[DocumentChunk]):
    """Repository for managing DocumentChunk entities."""

    def __init__(self, session: AsyncSession):
        super().__init__(model=DocumentChunk, session=session)

    async def get_by_document(self, document_id: uuid.UUID) -> Sequence[DocumentChunk]:
        """Retrieves all chunks for a specific document, ordered by chunk_index."""
        stmt = (
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def delete_by_document(self, document_id: uuid.UUID) -> None:
        """Deletes all chunks associated with a specific document."""
        stmt = delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        await self.session.execute(stmt)
        await self.session.flush()

    async def get_chunks_without_embeddings(
        self, model_name: str
    ) -> Sequence[DocumentChunk]:
        """Retrieves all chunks that do not have embeddings from the specified model."""
        stmt = select(DocumentChunk).where(
            (DocumentChunk.embedding.is_(None))
            | (DocumentChunk.embedding_model.is_(None))
            | (DocumentChunk.embedding_model != model_name)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    @property
    def postgres(self) -> bool:
        return self.session.get_bind().dialect.name == "postgresql"

    async def nearest(self, document_id, world_id, model, query, limit):
        from models.document import Document

        distance = DocumentChunk.embedding_vector.cosine_distance(query)
        stmt = (
            select(DocumentChunk, distance)
            .join(Document)
            .where(
                Document.world_id == world_id,
                DocumentChunk.document_id == document_id,
                DocumentChunk.embedding_model == model,
                DocumentChunk.embedding_vector.is_not(None),
            )
            .order_by(distance, DocumentChunk.chunk_index)
            .limit(limit)
        )
        return [
            {"chunk": chunk, "score": 1 - float(d)}
            for chunk, d in await self.session.execute(stmt)
        ]

    async def replace(self, document_id, rows):
        await self.delete_by_document(document_id)
        self.session.add_all(rows)
        await self.session.commit()
        return rows

import os
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from config.settings import get_settings
from services.embedding import EmbeddingService
from services.query_cache import query_vector


async def check_cache(monkeypatch, url):
    monkeypatch.setattr(get_settings(), "redis_url", url)
    doc = SimpleNamespace(id=uuid4(), world_id=uuid4(), checksum="a", updated_at=None)
    encoder = EmbeddingService()
    encoder.generate_embedding = MagicMock(return_value=[1.0] * 384)
    for _ in range(2):
        assert await query_vector(encoder, doc, "q") == [1.0] * 384
    assert encoder.generate_embedding.call_count == 1
    doc.checksum = "b"
    await query_vector(encoder, doc, "q")
    doc.world_id = uuid4()
    await query_vector(encoder, doc, "q")
    assert encoder.generate_embedding.call_count == 3
    return encoder, doc


async def test_cache(monkeypatch):
    from unittest.mock import AsyncMock

    values = {}
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.get.side_effect = values.get
    client.set.side_effect = lambda k, v, ex: values.update({k: v})
    monkeypatch.setattr("services.query_cache.Redis.from_url", lambda *a, **kw: client)
    await check_cache(monkeypatch, "redis://localhost")
    assert client.set.call_args.kwargs["ex"] == 900


async def test_cache_failure(monkeypatch):
    from redis.exceptions import ConnectionError

    monkeypatch.setattr(
        "services.query_cache.Redis.from_url", MagicMock(side_effect=ConnectionError())
    )
    encoder = EmbeddingService()
    encoder.generate_embedding = MagicMock(return_value=[1.0] * 384)
    monkeypatch.setattr(get_settings(), "redis_url", "redis://localhost")
    assert await query_vector(encoder, MagicMock(checksum="a"), "q") == [1.0] * 384


async def test_redis(monkeypatch):
    if not os.getenv("TEST_REDIS_URL"):
        pytest.skip("Needs isolated Redis")
    import asyncio

    encoder, doc = await check_cache(monkeypatch, os.environ["TEST_REDIS_URL"])
    monkeypatch.setattr(get_settings(), "cache_ttl", 2)
    await query_vector(encoder, doc, "short-lived")
    await query_vector(encoder, doc, "short-lived")
    assert encoder.generate_embedding.call_count == 4
    await asyncio.sleep(2.1)
    await query_vector(encoder, doc, "short-lived")
    assert encoder.generate_embedding.call_count == 5


@pytest.mark.parametrize("dialect", ["sqlite", "postgresql"])
async def test_rank(dialect, db_session):
    from unittest.mock import AsyncMock

    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from models.document import Document
    from models.document_chunk import DocumentChunk
    from models.world import World
    from repositories.document import DocumentRepository
    from repositories.document_chunk import DocumentChunkRepository
    from services.retrieval import RetrievalService

    engine = None
    if dialect == "postgresql":
        url = os.getenv("TEST_POSTGRES_URL")
        if not url:
            pytest.skip("Needs migrated isolated PostgreSQL")
        assert url.startswith("postgresql+")
        engine = create_async_engine(url)
    async with AsyncSession(engine or db_session.bind) as session:
        world = World(name="Ranking")
        session.add(world)
        await session.flush()
        doc = Document(world_id=world.id, filename="rank.txt")
        session.add(doc)
        await session.flush()
        encoder = EmbeddingService()
        query = [1.0] + [0.0] * 383
        encoder.generate_embedding = lambda text: query
        for i, v in enumerate(
            [[-1.0] + [0.0] * 383, [0.0, 1.0] + [0.0] * 382, query, [1.0], None]
        ):
            session.add(
                DocumentChunk(
                    document_id=doc.id,
                    chunk_index=i,
                    text=str(i),
                    embedding=v,
                    embedding_model=encoder.model_name,
                )
            )
        await session.flush()
        tasks = AsyncMock()
        tasks.get.return_value = SimpleNamespace(
            title="q", description="", document_id=doc.id, world_id=world.id
        )
        repo = DocumentChunkRepository(session)
        hits = await RetrievalService(
            DocumentRepository(session), repo, tasks, encoder
        ).retrieve_chunks(uuid4(), 2)
        assert [(r["chunk"].chunk_index, r["score"]) for r in hits] == [
            (2, 1.0),
            (1, 0.0),
        ]
        if engine:
            assert not await repo.nearest(doc.id, uuid4(), encoder.model_name, query, 2)
        await session.rollback()
    if engine:
        await engine.dispose()

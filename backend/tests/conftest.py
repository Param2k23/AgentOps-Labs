"""
Pytest configuration and shared fixtures for backend tests.

Uses an in-memory SQLite database via aiosqlite with StaticPool so all async
connections share the same memory instance.
"""

import os
from collections.abc import AsyncGenerator
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ.update(
    DATABASE_URL="sqlite+aiosqlite:///:memory:",
    REDIS_URL="",
    GEMINI_API_KEY="",
    OPENROUTER_API_KEY="",
    HF_HUB_OFFLINE="1",
    LLM_PROVIDER="gemini",
)
from core.database import Base  # noqa: E402 - isolate settings before engine creation


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    from config.settings import get_settings

    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))

    async def blocked(**kwargs):
        pytest.fail("Unexpected model request")

    monkeypatch.setattr("services.llm.litellm.acompletion", blocked)


@pytest.fixture
def model_calls(monkeypatch):
    import json

    from services.llm import LiteProvider

    calls = []

    async def generate(self, prompt, model, **kwargs):
        calls.append(prompt)
        scores = dict.fromkeys(
            [
                "accuracy",
                "groundedness",
                "citation_score",
                "retrieval_score",
                "hallucination_score",
                "tool_success",
                "overall_score",
            ],
            90,
        )
        text = (
            json.dumps(dict(scores, feedback="Verified"))
            if "expert AI judge" in prompt
            else "14 days"
        )
        return dict(
            text=text,
            model=model,
            provider=self.name,
            total_tokens=5,
            prompt_tokens=3,
            completion_tokens=2,
        )

    monkeypatch.setattr(LiteProvider, "generate", generate)
    return calls


@pytest_asyncio.fixture(scope="function")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provides an isolated async SQLite database session for each test function."""
    import models  # noqa: F401 - register tables even when running one test module

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async with session_factory() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def async_client(db_session: AsyncSession) -> AsyncGenerator[Any, None]:
    """Test client for FastAPI that uses the test database session."""
    import httpx

    from core.app import app
    from core.database import get_db

    # Override get_db to return our test session
    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()

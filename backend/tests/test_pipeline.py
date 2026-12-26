from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from services.embedding import EmbeddingService
from services.llm import GeminiProvider, LLMTimeoutException


async def test_experiment(async_client, db_session, monkeypatch, model_calls):
    monkeypatch.setattr(
        "services.experiment.AsyncSessionFactory",
        async_sessionmaker(db_session.bind, expire_on_commit=False),
    )
    monkeypatch.setattr(
        EmbeddingService,
        "generate_embeddings",
        lambda self, texts: [[1.0] + [0.0] * 383 for _ in texts],
    )

    async def post(path, **kwargs):
        response = await async_client.post("/api/v1/" + path, **kwargs)
        response.raise_for_status()
        return response.json()["id"]

    world = await post("worlds", json={"name": "HR"})
    doc = await post(
        f"documents/worlds/{world}/upload",
        files={"file": ("policy.txt", b"Leave is 14 days.", "text/plain")},
    )
    task = await post(
        "tasks", json=dict(world_id=world, document_id=doc, title="How much leave?")
    )
    template = await post(
        "prompt-templates",
        json=dict(
            name="Policy",
            user_prompt_template="{{task_title}} {{task_description}} {{retrieved_context}}",
        ),
    )
    exp = await post(
        "experiments",
        json=dict(
            name="Leave",
            task_id=task,
            prompt_template_id=template,
            models=["gemini-2.5-flash", "google/gemma-4-31b-it:free"],
        ),
    )
    data = (await async_client.get(f"/api/v1/experiments/{exp}/compare")).json()
    from benchmark.metrics_collector import collect_platform_metrics

    metrics = await collect_platform_metrics(
        async_client, world, {}, {exp: {"total_runs": 2}}
    )
    assert metrics["evaluation"]["runs_executed"] == len(metrics["benchmark_runs"]) == 2
    assert len(data["runs"]) == 2
    for run in data["runs"]:
        assert run["status"] == "completed"
        assert run["total_tokens"] == 10 and run["estimated_cost"] is None
        assert run["response"] == "14 days" and run["overall_score"] == 90
        assert [e["stage"] for e in run["trace"]] == [
            "load",
            "context",
            "retrieve",
            "select_template",
            "build",
            "generate",
            "judge",
        ]
        assert run["trace"][2]["chunks"] == 1
        assert "Leave is" not in str(run["trace"])
        assert (
            await async_client.post("/api/v1/evaluation-runs/" + run["id"] + "/execute")
        ).status_code == 400
    assert len(model_calls) == 4 and "Leave is 14 days." in model_calls[0]
    assert data["summary"]["lowest_estimated_cost"] is None


async def test_adapter(monkeypatch):
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))],
        usage=SimpleNamespace(total_tokens=7),
        _hidden_params={"response_cost": 0.01},
    )
    call = AsyncMock(side_effect=[response, TimeoutError()])
    monkeypatch.setattr("services.llm.litellm.acompletion", call)
    provider = GeminiProvider(api_key=object())
    result = await provider.generate("prompt", "test", 3, 0)
    assert result["estimated_cost"] == 0.01 and result["total_tokens"] == 7
    assert call.call_args.kwargs["model"] == "gemini/test"
    assert call.call_args.kwargs["num_retries"] == 0
    with pytest.raises(LLMTimeoutException):
        await provider.generate("prompt", "test", 3, 0)


async def test_upload_limits_and_world(async_client, monkeypatch):
    from config.settings import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_bytes", 3)

    async def world(name):
        return (await async_client.post("/api/v1/worlds", json={"name": name})).json()[
            "id"
        ]

    a, b = await world("A"), await world("B")
    r = await async_client.post(
        f"/api/v1/documents/worlds/{a}/upload",
        files={"file": ("x.txt", b"1234", "text/plain")},
    )
    assert r.status_code == 400
    assert not list(__import__("pathlib").Path(get_settings().upload_dir).iterdir())
    doc = (
        await async_client.post(
            "/api/v1/documents", json=dict(world_id=a, filename="test.txt")
        )
    ).json()
    r = await async_client.post(
        "/api/v1/tasks", json=dict(world_id=b, document_id=doc["id"], title="Read")
    )
    assert r.status_code == 404


async def test_recover(db_session):
    from execution.recover import recover
    from models.evaluation_run import EvaluationRun
    from uuid import uuid4

    rows = [
        EvaluationRun(
            world_id=uuid4(), task_id=uuid4(), status=status, experiment_id=exp
        )
        for status, exp in [
            ("running", None),
            ("pending", uuid4()),
            ("pending", None),
            ("completed", None),
        ]
    ]
    db_session.add_all(rows)
    await db_session.commit()
    assert await recover(db_session) == 2
    await db_session.refresh(rows[2])
    assert rows[2].status == "pending"
    assert await recover(db_session) == 0


async def test_benchmark_scope(monkeypatch, tmp_path):
    from benchmark.metrics_collector import collect_platform_metrics
    from httpx import AsyncClient, MockTransport, Response

    rows = [
        dict(task_id="t", experiment_id="exp", world_id="world", id=i, status="timeout")
        for i in range(101)
    ]

    def handler(request):
        assert request.url.path.endswith("/experiments/exp/compare")
        return Response(200, json={"runs": rows})

    async with AsyncClient(transport=MockTransport(handler)) as client:
        stats = {"exp": {"total_runs": 101}}
        metrics = await collect_platform_metrics(client, "world", {}, stats)
        assert metrics["evaluation"]["failed_runs"] == 101
        assert metrics["model"]["success_rate_percent"] == 0
        assert metrics["evaluation"]["average_score"] is None
        from benchmark.report_generator import generate_reports

        monkeypatch.setattr("benchmark.config.OUTPUT_DIR", tmp_path)
        generate_reports(metrics)
        assert "Estimated Cost:** Unknown" in (tmp_path / "BENCHMARK.md").read_text()
        rows.pop()
        with pytest.raises(ValueError):
            await collect_platform_metrics(client, "world", {}, stats)

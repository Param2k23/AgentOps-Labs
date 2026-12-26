"""Seed a dedicated, migrated demo DB through the real API with mocked LLM calls."""

import asyncio
import json
import os
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx

CASES = [
    ("Leave", "How much annual leave is available?", "14 days"),
    ("Support", "How soon must support acknowledge a priority incident?", "15 minutes"),
]


async def mock_call(self, prompt, model, **kwargs):
    if "expert AI judge" in prompt:
        score = 85 if "approximately" in prompt else 95
        scores = dict.fromkeys(
            (
                "accuracy groundedness citation_score retrieval_score "
                "hallucination_score tool_success overall_score"
            ).split(),
            score,
        )
        text = json.dumps(dict(scores, feedback="Synthetic score from a mocked judge"))
    else:
        answer = next(answer for _, _, answer in CASES if answer in prompt)
        prefix = "approximately " if self.name == "openrouter" else ""
        text = f"[Mock] {prefix}{answer}"
    return dict(
        text=text,
        model=model,
        provider=self.name,
        total_tokens=5,
        prompt_tokens=3,
        completion_tokens=2,
    )


async def seed():
    from core.app import app

    tag = "Synthetic " + uuid4().hex[:8]
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://demo/api/v1/"
    ) as client:

        async def post(path, **kwargs):
            return (await client.post(path, **kwargs)).raise_for_status().json()["id"]

        world = await post("worlds", json={"name": f"{tag} Northwind Operations"})
        for name, question, answer in CASES:
            policy = f"Northwind policy. {question} {answer}."
            doc = await post(
                f"documents/worlds/{world}/upload",
                files={"file": (name + ".txt", policy.encode(), "text/plain")},
            )
            task = await post(
                "tasks",
                json=dict(
                    world_id=world,
                    document_id=doc,
                    title=question,
                    ground_truth=answer,
                ),
            )
            hits = (
                (await client.get(f"tasks/{task}/retrieval")).raise_for_status().json()
            )
            if not hits or answer not in hits[0]["text"]:
                raise RuntimeError("Expected policy was not retrieved")
            template = await post(
                "prompt-templates",
                json=dict(
                    name=f"{tag} {name}",
                    user_prompt_template=(
                        "Use only this policy: {{retrieved_context}}\n{{task_title}}"
                    ),
                ),
            )
            exp = await post(
                "experiments",
                json=dict(
                    name=f"{tag} {name}",
                    task_id=task,
                    prompt_template_id=template,
                    models=["gemini-2.5-flash", "google/gemma-4-31b-it:free"],
                ),
            )
            data = (
                (await client.get(f"experiments/{exp}/compare"))
                .raise_for_status()
                .json()
            )
            runs = data["runs"]
            if (
                len(runs) != 2
                or any(r["status"] != "completed" or not r["trace"] for r in runs)
                or sorted(r["overall_score"] for r in runs) != [85, 95]
            ):
                raise RuntimeError(f"Check experiment {exp}")
            print(
                tag,
                f"/experiments/{exp}",
                f"/api/v1/tasks/{task}/retrieval",
                f"/api/v1/evaluation-runs/{runs[0]['id']}",
            )


async def main():
    from core.database import engine
    from services.llm import LiteProvider

    try:
        with (
            patch.object(LiteProvider, "generate", mock_call),
            patch(
                "services.llm.litellm.acompletion",
                AsyncMock(side_effect=RuntimeError("Offline demo")),
            ),
        ):
            await seed()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    os.environ.update(
        GEMINI_API_KEY="",
        OPENROUTER_API_KEY="",
        LLM_PROVIDER="gemini",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
        LANGSMITH_TRACING="false",
        LANGCHAIN_TRACING_V2="false",
    )
    asyncio.run(main())

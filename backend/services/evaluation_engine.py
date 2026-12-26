import asyncio
from datetime import UTC, datetime
from time import perf_counter
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from core.exceptions import BadRequestException, NotFoundException
from execution.state import RunState
from repositories.evaluation_run import EvaluationRunRepository
from repositories.prompt_template import PromptTemplateRepository
from repositories.task import TaskRepository
from schemas.evaluation_run import EvaluationRunResponse
from services.judge import JudgeService
from services.llm import (
    LLMAuthException,
    LLMProviderException,
    LLMRateLimitException,
    LLMService,
    LLMTimeoutException,
)
from services.prompt_builder import PromptBuilder
from services.retrieval import RetrievalService


class EvaluationEngineService:
    """Service responsible for executing EvaluationRuns."""

    def __init__(
        self,
        evaluation_run_repository: EvaluationRunRepository,
        task_repository: TaskRepository,
        prompt_template_repository: PromptTemplateRepository,
        retrieval_service: RetrievalService,
        llm_service: LLMService,
        judge_service: JudgeService,
    ):
        self.evaluation_run_repository = evaluation_run_repository
        self.task_repository = task_repository
        self.prompt_template_repository = prompt_template_repository
        self.retrieval_service = retrieval_service
        self.llm_service = llm_service
        self.judge_service = judge_service

        graph = StateGraph(RunState)
        stages = [
            self.load,
            self.context,
            self.retrieve,
            self.select_template,
            self.build,
            self.generate,
            self.judge,
        ]
        graph.add_edge(START, "load")
        for stage, following in zip(stages, stages[1:] + [self.persist], strict=True):
            name = stage.__name__
            graph.add_node(name, self.traced(stage))
            graph.add_conditional_edges(
                name,
                self.route,
                {"next": following.__name__, "retry": name, "failed": "fail"},
            )
        graph.add_node("persist", self.traced(self.persist))
        graph.add_node("fail", self.fail)
        graph.add_conditional_edges(
            "persist", self.route, {"next": END, "failed": "fail"}
        )
        graph.add_edge("fail", END)
        self.graph = graph.compile()

    @staticmethod
    def route(state: RunState) -> str:
        return (
            "failed"
            if state.get("failure")
            else "retry"
            if state.get("retry")
            else "next"
        )

    def traced(self, stage):
        async def invoke(state: RunState):
            start = perf_counter()
            name = stage.__name__
            event = {
                "stage": name,
                "started_at": datetime.now(UTC).isoformat(),
                "retry": int(state.get("retry", False)),
            }
            try:
                if event["retry"]:
                    await asyncio.sleep(1)
                updates = await stage(state)
                if "chunks" in updates:
                    event["chunks"] = len(updates["chunks"])
                for key in ("answer", "scores"):
                    if key in updates:
                        data = updates[key]
                        event.update(
                            {
                                k: data.get(k)
                                for k in (
                                    "provider",
                                    "model",
                                    "prompt_tokens",
                                    "completion_tokens",
                                    "estimated_cost",
                                    "overall_score",
                                    "repairs",
                                )
                            }
                        )
            except Exception as exc:
                if name == "load":
                    raise
                status = {
                    LLMRateLimitException: "rate_limited",
                    LLMTimeoutException: "timeout",
                    LLMProviderException: "provider_error",
                    LLMAuthException: "invalid_api_key",
                }.get(type(exc), "failed")
                event["error"] = status
                if (
                    name == "generate"
                    and status == "rate_limited"
                    and not event["retry"]
                ):
                    updates = {"retry": True}
                else:
                    updates = {"failure": status, "failed_stage": name}
            event.update(
                duration_ms=round((perf_counter() - start) * 1000, 2),
                completed_at=datetime.now(UTC).isoformat(),
            )
            return {"retry": False, **updates, "events": [*state["events"], event]}

        return invoke

    async def load(self, s: RunState):
        repo = self.evaluation_run_repository
        run = await repo.get(s["run_id"])
        if run is None:
            raise NotFoundException(detail="Evaluation run not found.")
        if not await repo.claim(run.id):
            raise BadRequestException(detail="Run already claimed.")
        return {"run": run}

    async def context(self, s: RunState):
        task = await self.task_repository.get(s["run"].task_id)
        if not task or task.world_id != s["run"].world_id:
            raise ValueError
        return {"task": task}

    async def retrieve(self, s: RunState):
        hits = await self.retrieval_service.retrieve_chunks(s["task"].id, top_k=3)
        return {"chunks": [hit["chunk"].text for hit in hits]}

    async def select_template(self, s: RunState):
        repo = self.prompt_template_repository
        key = s["run"].prompt_template_id
        template = await repo.get(key) if key else await repo.get_default()
        if not template:
            raise ValueError
        return {"template": template}

    async def build(self, s: RunState):
        task = s["task"]
        prompt = PromptBuilder.build(
            s["template"],
            task.title or "Untitled Task",
            task.description or "",
            s["chunks"],
        )
        await self.evaluation_run_repository.session.commit()
        return {"prompt": prompt}

    async def generate(self, s: RunState):
        return {
            "answer": await self.llm_service.generate_response(
                prompt=s["prompt"], model=s["run"].model_name
            )
        }

    async def judge(self, s: RunState):
        task = s["task"]
        return {
            "scores": await self.judge_service.evaluate(
                task_title=task.title,
                task_description=task.description or "",
                chunks=s["chunks"],
                ground_truth=task.ground_truth,
                rubric=task.rubric,
                generated_response=s["answer"]["text"],
            )
        }

    async def persist(self, s: RunState):
        a, b = s["answer"], s["scores"]
        metrics = {
            key: b.get(key)
            for key in (
                "accuracy",
                "groundedness",
                "citation_score",
                "retrieval_score",
                "hallucination_score",
                "overall_score",
                "feedback",
                "tool_success",
            )
        }
        for key in (
            "latency_ms",
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
            "estimated_cost",
        ):
            metrics[key] = (
                None if a.get(key) is None or b.get(key) is None else a[key] + b[key]
            )
        await self.evaluation_run_repository.update(
            s["run"],
            status="completed",
            completed_at=datetime.now(UTC),
            trace=s["events"],
            response=a["text"],
            model_name=a["model"],
            provider=a["provider"],
            prompt_template_id=s["template"].id,
            **metrics,
        )
        return {}

    async def fail(self, s: RunState):
        repo = self.evaluation_run_repository
        await repo.session.rollback()
        run = await repo.get(s["run_id"])
        stage = s["failed_stage"]
        label = {
            "generate": "LLM Generation Failed",
            "judge": "Judge Evaluation Failed",
        }.get(stage, f"{stage} failed")
        answer = s.get("answer", {})
        await repo.update(
            run,
            provider=answer.get("provider"),
            response=answer.get("text"),
            prompt_tokens=answer.get("prompt_tokens"),
            completion_tokens=answer.get("completion_tokens"),
            total_tokens=answer.get("total_tokens"),
            latency_ms=answer.get("latency_ms"),
            status=s["failure"],
            completed_at=datetime.now(UTC),
            trace=s["events"],
            error_message=label,
            feedback=label,
        )
        return {}

    async def execute_run(self, eval_run_id: UUID) -> EvaluationRunResponse:
        await self.graph.ainvoke({"run_id": eval_run_id, "events": []})
        return EvaluationRunResponse.model_validate(
            await self.evaluation_run_repository.get(eval_run_id)
        )

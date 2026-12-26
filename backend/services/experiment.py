import uuid

from fastapi import BackgroundTasks

from core.database import AsyncSessionFactory
from models.evaluation_run import EvaluationRun
from models.experiment import Experiment
from repositories.document import DocumentRepository
from repositories.document_chunk import DocumentChunkRepository
from repositories.evaluation_run import EvaluationRunRepository
from repositories.experiment import ExperimentRepository
from repositories.prompt_template import PromptTemplateRepository
from repositories.task import TaskRepository
from services.embedding import EmbeddingService
from services.evaluation_engine import EvaluationEngineService
from services.judge import JudgeService
from services.retrieval import RetrievalService


async def execute_run_in_background(run_id: uuid.UUID):
    """Creates a new DB session and executes the run."""
    async with AsyncSessionFactory() as session:
        # We must re-instantiate the engine service with the new session
        eval_run_repo = EvaluationRunRepository(session=session)
        task_repo = TaskRepository(session=session)

        doc_repo = DocumentRepository(session=session)
        chunk_repo = DocumentChunkRepository(session=session)
        prompt_repo = PromptTemplateRepository(session=session)
        embedding_svc = EmbeddingService()
        retrieval_svc = RetrievalService(doc_repo, chunk_repo, task_repo, embedding_svc)

        from api.dependencies import get_llm_service

        llm_svc = get_llm_service()
        judge_svc = JudgeService(llm_service=llm_svc)

        engine = EvaluationEngineService(
            evaluation_run_repository=eval_run_repo,
            task_repository=task_repo,
            prompt_template_repository=prompt_repo,
            retrieval_service=retrieval_svc,
            llm_service=llm_svc,
            judge_service=judge_svc,
        )

        try:
            await engine.execute_run(run_id)
        except Exception:
            import logging

            await session.rollback()
            logging.getLogger(__name__).error(
                "Execution interrupted for run %s", run_id
            )
            # Continue the remaining BackgroundTasks after an infrastructure error.
            return


class ExperimentService:
    def __init__(
        self,
        experiment_repository: ExperimentRepository,
        evaluation_run_repository: EvaluationRunRepository,
        task_repository: TaskRepository,
    ):
        self.experiment_repository = experiment_repository
        self.evaluation_run_repository = evaluation_run_repository
        self.task_repository = task_repository

    async def create_experiment_and_run(
        self,
        name: str,
        description: str | None,
        task_id: uuid.UUID,
        models: list[str],
        background_tasks: BackgroundTasks,
        prompt_template_id: uuid.UUID | None = None,
    ) -> Experiment:
        task = await self.task_repository.get(task_id)
        if not task:
            raise ValueError(f"Task with id {task_id} not found")

        from config.models import MODEL_REGISTRY
        from core.exceptions import BadRequestException

        for model in models:
            model_info = MODEL_REGISTRY.get(model)
            if not model_info or not model_info.get("enabled"):
                raise BadRequestException(detail=f"Unsupported model: {model}")

        session = self.experiment_repository.session
        if prompt_template_id and not await PromptTemplateRepository(session).get(
            prompt_template_id
        ):
            raise ValueError("Prompt template not found")
        experiment = Experiment(
            name=name,
            description=description,
            task_id=task_id,
            prompt_template_id=prompt_template_id,
        )
        session.add(experiment)
        await session.flush()
        runs = [
            EvaluationRun(
                task_id=task_id,
                world_id=task.world_id,
                experiment_id=experiment.id,
                prompt_template_id=prompt_template_id,
                model_name=model,
                status="pending",
            )
            for model in models
        ]
        session.add_all(runs)
        await session.commit()
        for run in runs:
            background_tasks.add_task(execute_run_in_background, run.id)
        return experiment

    async def get_experiment_summary(self, experiment_id: uuid.UUID) -> dict:
        experiment = await self.experiment_repository.get_with_runs(experiment_id)
        if not experiment:
            raise ValueError("Experiment not found")

        runs = experiment.evaluation_runs

        summary = {
            "highest_overall_score": None,
            "highest_accuracy": None,
            "best_groundedness": None,
            "best_retrieval": None,
            "lowest_hallucination": None,
            "fastest_model": None,
            "lowest_token_usage": None,
            "lowest_estimated_cost": None,
        }

        if not runs:
            return {"experiment": experiment, "runs": runs, "summary": summary}

        completed_runs = [r for r in runs if r.status == "completed"]

        if completed_runs:
            summary["highest_overall_score"] = max(
                completed_runs,
                key=lambda r: (
                    float(r.overall_score) if r.overall_score is not None else -1
                ),
            ).model_name
            summary["highest_accuracy"] = max(
                completed_runs,
                key=lambda r: (float(r.accuracy) if r.accuracy is not None else -1),
            ).model_name
            summary["best_groundedness"] = max(
                completed_runs,
                key=lambda r: (
                    float(r.groundedness) if r.groundedness is not None else -1
                ),
            ).model_name
            summary["best_retrieval"] = max(
                completed_runs,
                key=lambda r: (
                    float(r.retrieval_score) if r.retrieval_score is not None else -1
                ),
            ).model_name

            summary["lowest_hallucination"] = max(
                completed_runs,
                key=lambda r: (
                    float(r.hallucination_score)
                    if r.hallucination_score is not None
                    else -1
                ),
            ).model_name
            summary["fastest_model"] = min(
                completed_runs,
                key=lambda r: (
                    r.latency_ms if r.latency_ms is not None else float("inf")
                ),
            ).model_name
            summary["lowest_token_usage"] = min(
                completed_runs,
                key=lambda r: (
                    r.total_tokens if r.total_tokens is not None else float("inf")
                ),
            ).model_name

            if all(r.estimated_cost is not None for r in completed_runs):
                summary["lowest_estimated_cost"] = min(
                    completed_runs, key=lambda r: r.estimated_cost
                ).model_name

        return {"experiment": experiment, "runs": runs, "summary": summary}

    async def get_all_experiments(self) -> list[dict]:
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        from models.experiment import Experiment

        # We need to load prompt_template as well
        stmt = (
            select(Experiment)
            .options(
                selectinload(Experiment.evaluation_runs),
                selectinload(Experiment.task),
                selectinload(Experiment.prompt_template),
            )
            .order_by(Experiment.created_at.desc())
        )
        result = await self.experiment_repository.session.execute(stmt)
        experiments = result.scalars().all()

        results = []
        for exp in experiments:
            runs = exp.evaluation_runs
            total_runs = len(runs)
            completed_runs = sum(1 for r in runs if r.status == "completed")
            failed_runs = sum(
                1
                for r in runs
                if r.status
                in [
                    "failed",
                    "provider_error",
                    "invalid_api_key",
                    "timeout",
                    "rate_limited",
                ]
            )
            pending_runs = sum(1 for r in runs if r.status == "pending")
            running_runs = sum(1 for r in runs if r.status == "running")

            # Status logic
            if total_runs == 0:
                status = "pending"
            elif pending_runs == total_runs:
                status = "pending"
            elif completed_runs == total_runs:
                status = "completed"
            elif failed_runs == total_runs:
                status = "failed"
            elif completed_runs > 0 and (completed_runs + failed_runs == total_runs):
                status = "partial"
            else:
                status = "running"

            models = list(set(r.model_name for r in runs if r.model_name))

            best_overall_score = None
            if completed_runs > 0:
                scores = [
                    float(r.overall_score)
                    for r in runs
                    if r.status == "completed" and r.overall_score is not None
                ]
                if scores:
                    best_overall_score = max(scores)

            results.append(
                {
                    "id": exp.id,
                    "name": exp.name,
                    "description": exp.description,
                    "task_name": exp.task.title if exp.task else "Unknown Task",
                    "created_at": exp.created_at,
                    "updated_at": exp.updated_at,
                    "status": status,
                    "total_runs": total_runs,
                    "completed_runs": completed_runs,
                    "failed_runs": failed_runs,
                    "best_overall_score": best_overall_score,
                    "prompt_template_name": exp.prompt_template.name
                    if exp.prompt_template
                    else None,
                    "prompt_template_version": exp.prompt_template.version
                    if exp.prompt_template
                    else None,
                    "models": models,
                }
            )

        return results

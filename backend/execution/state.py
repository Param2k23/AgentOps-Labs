from typing import Any, TypedDict
from uuid import UUID

from models.evaluation_run import EvaluationRun
from models.prompt_template import PromptTemplate
from models.task import Task


class RunState(TypedDict, total=False):
    run_id: UUID
    run: EvaluationRun
    task: Task
    template: PromptTemplate
    chunks: list[str]
    prompt: str
    answer: dict[str, Any]
    scores: dict[str, Any]
    events: list[dict[str, Any]]
    retry: bool
    failure: str
    failed_stage: str

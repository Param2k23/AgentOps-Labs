import json
import logging
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from services.llm import LLMService

logger = logging.getLogger(__name__)


class JudgeParsingException(Exception):
    """Exception raised when the Judge output cannot be parsed into the expected JSON schema."""

    pass


class JudgeResult(BaseModel):
    accuracy: float = Field(
        ...,
        ge=0,
        le=100,
        description="Score between 0 and 100 representing correctness.",
    )
    groundedness: float = Field(
        ...,
        ge=0,
        le=100,
        description="Score between 0 and 100 for how well response is supported by context.",
    )
    citation_score: float = Field(
        ...,
        ge=0,
        le=100,
        description="Score between 0 and 100 for correct citation usage.",
    )
    retrieval_score: float = Field(
        ...,
        ge=0,
        le=100,
        description="Score between 0 and 100 for quality of retrieved context.",
    )
    hallucination_score: float = Field(
        ...,
        ge=0,
        le=100,
        description="Score representing absence of hallucinations (100 = no hallucination, 0 = completely fabricated).",
    )
    tool_success: float = Field(
        ...,
        ge=0,
        le=100,
        description="Score between 0 and 100 for tool execution success.",
    )
    overall_score: float = Field(
        ..., ge=0, le=100, description="Aggregate overall score between 0 and 100."
    )
    feedback: str = Field(
        ..., description="Detailed textual feedback explaining the scores."
    )
    reasoning: str | None = Field(
        default=None, description="Step-by-step reasoning for the assigned scores."
    )


class JudgeService:
    """Service to evaluate generated responses using an LLM-as-a-judge."""

    def __init__(self, llm_service: LLMService):
        self.llm_service = llm_service

    def _build_evaluation_prompt(
        self,
        task_title: str,
        task_description: str,
        chunks: list[str],
        ground_truth: str | None,
        rubric: str | None,
        generated_response: str,
    ) -> str:
        context_str = "\n\n".join(chunks) if chunks else "No relevant context provided."

        prompt = (
            "You are an expert AI judge evaluating a generated response against a specific task.\n\n"
            f"### Task Title:\n{task_title}\n\n"
            f"### Task Description:\n{task_description}\n\n"
            f"### Retrieved Context:\n{context_str}\n\n"
            f"### Ground Truth (if any):\n{ground_truth or 'N/A'}\n\n"
            f"### Grading Rubric (if any):\n{rubric or 'N/A'}\n\n"
            f"### Generated Response to Evaluate:\n{generated_response}\n\n"
            "### Instructions:\n"
            "Evaluate the Generated Response based on the Task Description, Retrieved Context, and Rubric.\n"
            "You must calculate the following metrics, strictly between 0 and 100:\n"
            "\n"
            "1. Accuracy (0-100)\n"
            "- Measure task completion against the task description, ground truth, and rubric.\n"
            "- Missing major required sections should significantly reduce accuracy.\n"
            "- Are the facts correct?\n"
            "\n"
            "2. Groundedness (0-100)\n"
            "- Are all claims supported by the retrieved context?\n"
            "- Penalize unsupported claims.\n"
            "\n"
            "3. Citation Score (0-100)\n"
            "- Reward responses that actually use information from retrieved chunks.\n"
            "- Penalize answers that ignore important retrieved evidence.\n"
            "- If important retrieved facts are omitted, citation_score should decrease.\n"
            "- If retrieved evidence is used well, citation_score should be high.\n"
            "\n"
            "4. Retrieval Score (0-100)\n"
            "- Score how well the retrieval pipeline supplied enough information to answer the task.\n"
            "- If retrieved chunks contain everything needed, retrieval_score should be near 100.\n"
            "- Penalize ONLY when retrieval misses required evidence.\n"
            "\n"
            "5. Hallucination Score (0-100)\n"
            "- Score represents the ABSENCE of hallucinations.\n"
            "- 100 = No unsupported claims.\n"
            "- 0 = Response is mostly fabricated.\n"
            "- If every statement is grounded in retrieved chunks, hallucination_score should be 100.\n"
            "- Do NOT confuse hallucination with missing information.\n"
            "\n"
            "6. Tool Success (0-100)\n"
            "- Did the retrieval + generation pipeline execute successfully?\n"
            "- If everything completed normally, score should generally be high.\n"
            "\n"
            "7. Overall Score\n"
            "- Compute as a weighted average:\n"
            "    Accuracy: 30%\n"
            "    Groundedness: 20%\n"
            "    Citation: 15%\n"
            "    Retrieval: 15%\n"
            "    Hallucination: 10%\n"
            "    Tool Success: 10%\n"
            "\n"
            "8. Feedback\n"
            "- Explain what was correct.\n"
            "- Explain what was missing.\n"
            "- Explain why each reduced metric lost points.\n"
            "- Provide concrete suggestions for improvement.\n"
            "\n"
            "Return ONLY valid JSON.\n"
            "Do NOT use markdown.\n"
            "Do NOT wrap the JSON in ```json.\n"
            "Do NOT include explanations before or after the JSON.\n"
            "\n"
            "The JSON schema must exactly be:\n"
            "{\n"
            '  "accuracy": number,\n'
            '  "groundedness": number,\n'
            '  "citation_score": number,\n'
            '  "retrieval_score": number,\n'
            '  "hallucination_score": number,\n'
            '  "tool_success": number,\n'
            '  "overall_score": number,\n'
            '  "feedback": "...",\n'
            '  "reasoning": "..."\n'
            "}\n"
        )
        return prompt

    def _build_retry_prompt(self, bad_json: str, error_msg: str) -> str:
        return (
            "You are an expert AI data formatter. "
            "The following JSON is malformed or missing fields. "
            "Please fix it and return ONLY valid JSON matching the schema.\n\n"
            f"Error encountered: {error_msg}\n\n"
            f"Bad JSON:\n{bad_json}\n\n"
            "Remember: Output STRICT VALID JSON only. No markdown formatting, no other text."
        )

    def _parse_json_result(self, text: str) -> JudgeResult:
        # Try to clean markdown formatting if the model still outputs it
        text = text.strip()
        if text.startswith("```json"):
            text = text[len("```json") :]
        if text.startswith("```"):
            text = text[len("```") :]
        if text.endswith("```"):
            text = text[: -len("```")]
        text = text.strip()

        try:
            return JudgeResult.model_validate_json(text)
        except ValidationError as e:
            raise JudgeParsingException(f"Schema validation failed: {str(e)}")
        except json.JSONDecodeError as e:
            raise JudgeParsingException(f"Invalid JSON format: {str(e)}")

    async def evaluate(
        self,
        task_title: str,
        task_description: str,
        chunks: list[str],
        ground_truth: str | None,
        rubric: str | None,
        generated_response: str,
    ) -> dict[str, Any]:
        """
        Evaluates the generated response and returns a dictionary with scores and metadata.
        Retries once if parsing fails.
        """
        prompt = self._build_evaluation_prompt(
            task_title,
            task_description,
            chunks,
            ground_truth,
            rubric,
            generated_response,
        )

        result = await self.llm_service.generate_raw(prompt)
        try:
            scores = self._parse_json_result(result["text"])
        except JudgeParsingException:
            repair = self._build_retry_prompt(
                result["text"], json.dumps(JudgeResult.model_json_schema())
            )
            second = await self.llm_service.generate_raw(repair)
            scores = self._parse_json_result(second["text"])
            for key in (
                "prompt_tokens",
                "completion_tokens",
                "total_tokens",
                "latency_ms",
                "estimated_cost",
            ):
                a, b = result.get(key), second.get(key)
                result[key] = None if a is None or b is None else a + b
            result["repairs"] = 1
        return {
            **{k: v for k, v in result.items() if k != "text"},
            **scores.model_dump(),
        }

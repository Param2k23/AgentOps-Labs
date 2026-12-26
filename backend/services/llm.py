import asyncio
import os
import time
from abc import ABC, abstractmethod
from typing import Any

from config.models import MODEL_REGISTRY
from config.settings import get_settings

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
import litellm  # noqa: E402 - set local pricing before importing LiteLLM

litellm.turn_off_message_logging = True
litellm.suppress_debug_info = True


class LLMException(Exception):
    """Base exception for LLM-related errors."""

    pass


class LLMRateLimitException(LLMException):
    pass


class LLMTimeoutException(LLMException):
    pass


class LLMProviderException(LLMException):
    pass


class LLMAuthException(LLMException):
    pass


class ProviderInterface(ABC):
    @abstractmethod
    async def generate(
        self, prompt: str, model: str, timeout: int, temperature: float
    ) -> dict[str, Any]: ...


class LiteProvider(ProviderInterface):
    name: str

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or getattr(get_settings(), f"{self.name}_api_key")

    async def generate(
        self, prompt: str, model: str, timeout: int, temperature: float
    ) -> dict[str, Any]:
        if not self.api_key:
            raise LLMAuthException("API key is missing")
        try:
            async with asyncio.timeout(timeout):
                response = await litellm.acompletion(
                    model=f"{self.name}/{model}",
                    messages=[{"role": "user", "content": prompt}],
                    temperature=temperature,
                    timeout=timeout,
                    api_key=self.api_key,
                    num_retries=0,
                    max_retries=0,
                )
            content = response.choices[0].message.content
            if not content or not content.strip():
                raise ValueError
        except litellm.RateLimitError:
            raise LLMRateLimitException("Rate limited") from None
        except (litellm.Timeout, TimeoutError):
            raise LLMTimeoutException("Request timed out") from None
        except (litellm.AuthenticationError, litellm.PermissionDeniedError):
            raise LLMAuthException("Authentication failed") from None
        except Exception:
            raise LLMProviderException("Provider request failed") from None
        usage = getattr(response, "usage", None)
        cost = getattr(response, "_hidden_params", {}).get("response_cost")
        return dict(
            text=content,
            provider=self.name,
            model=model,
            estimated_cost=cost if isinstance(cost, float | int) and cost > 0 else None,
            **{
                k: getattr(usage, k, None)
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            },
        )


class GeminiProvider(LiteProvider):
    name = "gemini"


class OpenRouterProvider(LiteProvider):
    name = "openrouter"


class LLMService:
    """Service orchestrating prompt construction and provider invocation."""

    def __init__(
        self,
        default_provider: ProviderInterface,
        default_model: str,
        timeout: int,
        temperature: float,
    ):
        self.default_provider = default_provider
        self.default_model = default_model
        self.timeout = timeout
        self.temperature = temperature

        # Initialize providers lazily or upfront
        self._providers = {
            "gemini": GeminiProvider(),
            "openrouter": OpenRouterProvider(),
        }

    def _get_provider_for_model(self, model: str) -> ProviderInterface:
        model_info = MODEL_REGISTRY.get(model)
        if model_info:
            provider_type = model_info["provider"]
            return self._providers.get(provider_type, self.default_provider)
        return self.default_provider

    async def generate_response(
        self,
        prompt: str | None = None,
        model: str | None = None,
        *,
        task_title: str = "",
        task_description: str = "",
        chunks: list[str] | None = None,
    ) -> dict[str, Any]:
        if prompt is None:
            prompt = "\n\n".join([task_title, task_description, *(chunks or [])])
        target = model or self.default_model
        provider = (
            self.default_provider
            if target == self.default_model
            else self._get_provider_for_model(target)
        )
        start = time.perf_counter()
        result = await provider.generate(
            prompt=prompt,
            model=target,
            timeout=self.timeout,
            temperature=self.temperature,
        )
        return {**result, "latency_ms": int((time.perf_counter() - start) * 1000)}

    async def generate_raw(
        self, prompt: str, model: str | None = None
    ) -> dict[str, Any]:
        return await self.generate_response(prompt, model)

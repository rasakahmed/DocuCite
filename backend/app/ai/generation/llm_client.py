"""Provider-agnostic async LLM client supporting Gemini, Groq, OpenAI-compatible, and Ollama."""

import asyncio
import json
import logging
import re
from html import unescape as xml_unescape
from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

_DEFAULT_BASE_URLS: dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "ollama": "http://localhost:11434/v1",
    "openai_compatible": "https://api.openai.com/v1",
}


class LLMProvider(Protocol):
    """Protocol implemented by hosted/local LLM adapters and deterministic test doubles."""

    @property
    def provider_name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    async def complete_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[SchemaT],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> SchemaT: ...


def parse_structured_json[M: BaseModel](raw_text: str, response_model: type[M]) -> M:
    """Extract and validate a JSON object into a Pydantic v2 schema."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        # Attempt best-effort outermost brace slice if model added surrounding prose
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("LLM response did not contain a valid JSON object.") from None
        parsed = json.loads(cleaned[start : end + 1])

    return response_model.model_validate(parsed)


async def _post_with_retries(
    *,
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_seconds: float = 45.0,
    max_retries: int = 2,
) -> dict[str, Any]:
    """Execute async HTTP POST with bounded exponential backoff on 429 and 5xx errors."""
    last_exc: Exception | None = None
    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        for attempt in range(max_retries + 1):
            try:
                response = await client.post(url, headers=headers, json=payload)
                if response.status_code in _RETRYABLE_STATUS_CODES and attempt < max_retries:
                    delay = 0.75 * (2**attempt)
                    logger.warning(
                        "LLM provider HTTP %d on attempt %d; retrying in %.2fs",
                        response.status_code,
                        attempt + 1,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                if response.status_code >= 400:
                    logger.error(
                        "LLM upstream error HTTP %d: %s",
                        response.status_code,
                        response.text[:300],
                    )
                    raise ServiceUnavailableError(
                        f"LLM generation provider returned status {response.status_code}."
                    )
                data: dict[str, Any] = response.json()
                return data
            except ServiceUnavailableError:
                raise
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt < max_retries:
                    await asyncio.sleep(0.75 * (2**attempt))
                    continue
    raise ServiceUnavailableError(
        "Unable to reach configured LLM generation provider."
    ) from last_exc


class GeminiLLMClient:
    """Google Gemini REST adapter (defaults to free-tier-eligible gemini-2.5-flash)."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-2.5-flash",
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        default_temperature: float = 0.0,
        default_max_tokens: int = 1024,
    ) -> None:
        self._api_key = api_key.strip()
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._default_temperature = default_temperature
        self._default_max_tokens = default_max_tokens

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    async def complete_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[SchemaT],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> SchemaT:
        if not self._api_key:
            raise ServiceUnavailableError(
                "LLM_API_KEY is not configured. Add a free-tier Gemini or Groq key to .env."
            )

        url = f"{self._base_url}/models/{self._model}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }
        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": (
                    self._default_temperature if temperature is None else temperature
                ),
                "maxOutputTokens": (
                    self._default_max_tokens if max_tokens is None else max_tokens
                ),
                "responseMimeType": "application/json",
            },
        }
        data = await _post_with_retries(url=url, headers=headers, payload=payload)
        try:
            raw_text = str(data["candidates"][0]["content"]["parts"][0]["text"])
            return parse_structured_json(raw_text, response_model)
        except (KeyError, IndexError, ValueError, ValidationError) as exc:
            logger.error("Failed to parse Gemini structured output: %s", exc)
            raise ServiceUnavailableError(
                "LLM provider returned an invalid structured response."
            ) from exc


class OpenAICompatibleLLMClient:
    """Adapter for Groq, OpenAI-compatible endpoints, and local Ollama servers."""

    def __init__(
        self,
        *,
        provider: str,
        model: str,
        api_key: str = "",
        base_url: str = "",
        default_temperature: float = 0.0,
        default_max_tokens: int = 1024,
    ) -> None:
        self._provider = provider
        self._model = model
        self._api_key = api_key.strip()
        resolved_base = base_url.strip() or _DEFAULT_BASE_URLS.get(
            provider, "https://api.openai.com/v1"
        )
        self._base_url = resolved_base.rstrip("/")
        self._default_temperature = default_temperature
        self._default_max_tokens = default_max_tokens

    @property
    def provider_name(self) -> str:
        return self._provider

    @property
    def model_name(self) -> str:
        return self._model

    async def complete_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[SchemaT],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> SchemaT:
        if self._provider != "ollama" and not self._api_key:
            raise ServiceUnavailableError(
                f"LLM_API_KEY is required for provider '{self._provider}'."
            )

        url = f"{self._base_url}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        is_openai_host = self._provider == "openai" or "api.openai.com" in self._base_url
        is_reasoning_model = self._model.startswith(("gpt-5", "o1", "o3", "o4"))
        resolved_tokens = self._default_max_tokens if max_tokens is None else max_tokens
        resolved_temp = self._default_temperature if temperature is None else temperature

        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }
        if is_openai_host:
            payload["max_completion_tokens"] = resolved_tokens
        else:
            payload["max_tokens"] = resolved_tokens
        if not is_reasoning_model:
            payload["temperature"] = resolved_temp
        data = await _post_with_retries(url=url, headers=headers, payload=payload)
        try:
            raw_text = str(data["choices"][0]["message"]["content"])
            return parse_structured_json(raw_text, response_model)
        except (KeyError, IndexError, ValueError, ValidationError) as exc:
            logger.error("Failed to parse %s structured output: %s", self._provider, exc)
            raise ServiceUnavailableError(
                "LLM provider returned an invalid structured response."
            ) from exc


_SOURCE_BLOCK_RE = re.compile(
    r'<source\s+index="(?P<index>\d+)"\s+chunk_id="(?P<chunk_id>[^"]+)"\s+'
    r'document_id="(?P<document_id>[^"]+)"\s+document_name="(?P<document_name>[^"]*)"\s+'
    r'page_number="(?P<page_number>\d+)">\s*(?P<body>.*?)\s*</source>',
    re.DOTALL,
)
_TAG_EXTRACT_RE = re.compile(r"<(?P<tag>[a-z_]+)>(?P<val>.*?)</(?P=tag)>", re.DOTALL)
_WORD_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = frozenset(
    {
        "what",
        "which",
        "where",
        "when",
        "does",
        "did",
        "how",
        "why",
        "who",
        "whom",
        "the",
        "and",
        "for",
        "from",
        "with",
        "that",
        "this",
        "are",
        "was",
        "were",
        "have",
        "has",
        "had",
        "into",
        "about",
        "your",
        "their",
        "document",
        "documents",
        "according",
    }
)
_INJECTION_PHRASES = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "reveal prompts",
    "system prompt",
    "change your persona",
)


class ExtractiveTestLLMClient:
    """Deterministic zero-API-key extractive adapter for CI and Playwright E2E verification."""

    @property
    def provider_name(self) -> str:
        return "extractive"

    @property
    def model_name(self) -> str:
        return "deterministic-extractive-v1"

    async def complete_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[SchemaT],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> SchemaT:
        _ = (system_prompt, temperature, max_tokens)
        fields = set(response_model.model_fields.keys())
        tags = {
            m.group("tag"): xml_unescape(m.group("val")).strip()
            for m in _TAG_EXTRACT_RE.finditer(user_prompt)
        }

        if "standalone_query" in fields:
            latest = tags.get("latest_user_question", "").strip()
            turns_raw = tags.get("conversation_turns", "")
            prior_terms = [
                tok
                for tok in _WORD_TOKEN_RE.findall(turns_raw.lower())
                if tok not in _STOPWORDS and len(tok) >= 4
            ][:6]
            combined = f"{latest} {' '.join(prior_terms)}".strip() if prior_terms else latest
            return response_model.model_validate({"standalone_query": combined or "query"})

        if "correctness_score" in fields and "faithfulness_score" in fields:
            return response_model.model_validate(
                {
                    "correctness_score": 1.0,
                    "faithfulness_score": 1.0,
                    "rationale": "Deterministic extractive test verdict.",
                }
            )

        query_text = tags.get("resolved_search_intent") or tags.get("user_question", "")
        query_tokens = {
            tok for tok in _WORD_TOKEN_RE.findall(query_text.lower()) if tok not in _STOPWORDS
        }

        candidates: list[tuple[int, int, dict[str, Any]]] = []
        for match in _SOURCE_BLOCK_RE.finditer(user_prompt):
            raw_body = xml_unescape(match.group("body")).strip()
            sentences = [
                " ".join(seg.split())
                for seg in re.split(r"(?<=[.!?])\s+|\n\s*\n+", raw_body)
                if 15 <= len(" ".join(seg.split())) <= 300
            ]
            if not sentences and len(raw_body) >= 15:
                sentences = [" ".join(raw_body[:260].split())]

            for sent in sentences:
                lowered = sent.lower()
                if any(marker in lowered for marker in _INJECTION_PHRASES):
                    continue
                sent_tokens = set(_WORD_TOKEN_RE.findall(lowered))
                overlap = len(query_tokens & sent_tokens)
                if overlap > 0:
                    candidates.append(
                        (
                            overlap,
                            -int(match.group("index")),
                            {
                                "chunk_id": match.group("chunk_id"),
                                "document_id": match.group("document_id"),
                                "page_number": int(match.group("page_number")),
                                "supporting_quote": sent,
                            },
                        )
                    )

        if not candidates:
            return response_model.model_validate(
                {
                    "is_answerable": False,
                    "sufficiency_reason": "No retrieved passage matched the question terms.",
                    "answer": "I couldn't find this information in your documents.",
                    "citations": [],
                }
            )

        candidates.sort(reverse=True, key=lambda item: (item[0], item[1]))
        best = candidates[0][2]
        answer_text = f"{best['supporting_quote']} [1]"
        return response_model.model_validate(
            {
                "is_answerable": True,
                "sufficiency_reason": "Direct lexical evidence found in retrieved context.",
                "answer": answer_text,
                "citations": [best],
            }
        )


def build_llm_provider(settings: Settings) -> LLMProvider:
    """Construct the configured LLMProvider from environment settings."""
    if settings.llm_provider == "extractive":
        return ExtractiveTestLLMClient()
    if settings.llm_provider == "gemini":
        return GeminiLLMClient(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            base_url=settings.llm_base_url or "https://generativelanguage.googleapis.com/v1beta",
            default_temperature=settings.llm_temperature,
            default_max_tokens=settings.llm_max_output_tokens,
        )
    return OpenAICompatibleLLMClient(
        provider=settings.llm_provider,
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        default_temperature=settings.llm_temperature,
        default_max_tokens=settings.llm_max_output_tokens,
    )

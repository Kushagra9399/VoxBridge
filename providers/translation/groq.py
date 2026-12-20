"""Groq chat-completions translation provider."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class TranslationResult:
    source_text: str
    translated_text: str
    detected_source_language: str | None
    target_language: str
    cached: bool = False


class GroqTranslator:
    """Translate finalized utterances with a configurable Groq chat model."""

    ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "openai/gpt-oss-120b",
        target_language: str = "en",
        cache_size: int = 512,
        timeout: float = 20.0,
        max_retries: int = 3,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("GROQ_API_KEY is required when TRANSLATION_PROVIDER=groq")
        if not model:
            raise ValueError("Groq model name is required")
        if not target_language:
            raise ValueError("target_language is required")
        if cache_size < 0 or max_retries < 0:
            raise ValueError("cache_size and max_retries must be non-negative")

        self.api_key = api_key
        self.model = model
        self.target_language = target_language
        self.cache_size = cache_size
        self.max_retries = max_retries
        self._cache: OrderedDict[tuple[str, str, str | None, str], TranslationResult] = OrderedDict()
        self._client = client or httpx.AsyncClient(timeout=timeout)
        self._owns_client = client is None
        self._lock = asyncio.Lock()

    async def translate(
        self,
        text: str,
        *,
        source_language: str | None = None,
    ) -> TranslationResult:
        source_text = text.strip()
        if not source_text:
            raise ValueError("Cannot translate empty text")

        key = (source_text, self.target_language, source_language, self.model)
        async with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                self._cache.move_to_end(key)
                return TranslationResult(
                    source_text=cached.source_text,
                    translated_text=cached.translated_text,
                    detected_source_language=cached.detected_source_language,
                    target_language=cached.target_language,
                    cached=True,
                )

        language_instruction = (
            f"The source language is {source_language}. " if source_language else
            "Automatically identify the source language. "
        )
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a professional speech translator. Translate the user's "
                        f"utterance into {self.target_language}. "
                        + language_instruction
                        + "Preserve the meaning, tone, names, numbers, and technical terms. "
                        "Keep natural spoken phrasing. Do not summarize, explain, add notes, "
                        "or include quotation marks. Return only the translated text."
                    ),
                },
                {"role": "user", "content": source_text},
            ],
        }
        data = await self._request(payload)
        try:
            translated = data["choices"][0]["message"]["content"]
            if not isinstance(translated, str) or not translated.strip():
                raise ValueError("empty model response")
            translated = translated.strip()
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise RuntimeError("Groq returned an empty or unexpected translation response") from exc

        result = TranslationResult(
            source_text=source_text,
            translated_text=translated,
            detected_source_language=source_language,
            target_language=self.target_language,
        )
        if self.cache_size:
            async with self._lock:
                self._cache[key] = result
                self._cache.move_to_end(key)
                while len(self._cache) > self.cache_size:
                    self._cache.popitem(last=False)
        return result

    async def _request(self, payload: dict) -> dict:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        for attempt in range(self.max_retries + 1):
            try:
                response = await self._client.post(
                    self.ENDPOINT,
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                return response.json()
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
                retryable = (
                    not isinstance(exc, httpx.HTTPStatusError)
                    or exc.response.status_code in (408, 409, 429, 500, 502, 503, 504)
                )
                if not retryable or attempt >= self.max_retries:
                    if isinstance(exc, httpx.HTTPStatusError):
                        detail = exc.response.text[:500]
                        raise RuntimeError(
                            f"Groq API HTTP {exc.response.status_code}: {detail}"
                        ) from exc
                    raise RuntimeError(f"Groq API request failed: {exc}") from exc
                await asyncio.sleep(0.25 * (2 ** attempt))
        raise RuntimeError("Groq request exhausted retries")

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

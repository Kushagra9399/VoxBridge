"""Google Cloud Translation - Basic v2 async client."""

from __future__ import annotations

import asyncio
import html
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


class GoogleCloudTranslator:
    """Translate text through Google's Basic v2 API with a bounded LRU cache."""

    ENDPOINT = "https://translation.googleapis.com/language/translate/v2"

    def __init__(
        self,
        api_key: str,
        *,
        target_language: str = "en",
        cache_size: int = 512,
        timeout: float = 15.0,
        client: httpx.AsyncClient | None = None,
        max_retries: int = 3,
    ) -> None:
        if not api_key:
            raise ValueError("Google Cloud Translation API key is required")
        if not target_language:
            raise ValueError("target_language is required")
        if cache_size < 0:
            raise ValueError("cache_size cannot be negative")
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative")

        self.api_key = api_key
        self.target_language = target_language
        self.cache_size = cache_size
        self.max_retries = max_retries
        self._cache: OrderedDict[tuple[str, str, str | None], TranslationResult] = OrderedDict()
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

        key = (source_text, self.target_language, source_language)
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

        payload: dict[str, str] = {
            "q": source_text,
            "target": self.target_language,
            "format": "text",
            "model": "nmt",
        }
        if source_language and source_language.lower() != "auto":
            payload["source"] = source_language

        response_data = await self._request(payload)
        try:
            item = response_data["data"]["translations"][0]
            translated = html.unescape(str(item["translatedText"])).strip()
            detected = item.get("detectedSourceLanguage")
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("Google Translation returned an unexpected response") from exc

        result = TranslationResult(
            source_text=source_text,
            translated_text=translated,
            detected_source_language=str(detected) if detected else None,
            target_language=self.target_language,
        )

        if self.cache_size:
            async with self._lock:
                self._cache[key] = result
                self._cache.move_to_end(key)
                while len(self._cache) > self.cache_size:
                    self._cache.popitem(last=False)
        return result

    async def _request(self, payload: dict[str, str]) -> dict:
        params = {"key": self.api_key}
        for attempt in range(self.max_retries + 1):
            try:
                response = await self._client.post(
                    self.ENDPOINT,
                    params=params,
                    data=payload,
                )
                if response.status_code in (429, 500, 502, 503, 504):
                    response.raise_for_status()
                response.raise_for_status()
                data = response.json()
                if "error" in data:
                    raise RuntimeError(f"Google Translation API error: {data['error']}")
                return data
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
                retryable = (
                    not isinstance(exc, httpx.HTTPStatusError)
                    or exc.response.status_code in (429, 500, 502, 503, 504)
                )
                if not retryable or attempt >= self.max_retries:
                    if isinstance(exc, httpx.HTTPStatusError):
                        detail = exc.response.text[:500]
                        raise RuntimeError(
                            f"Google Translation HTTP {exc.response.status_code}: {detail}"
                        ) from exc
                    raise RuntimeError(f"Google Translation request failed: {exc}") from exc
                await asyncio.sleep(0.25 * (2 ** attempt))
        raise RuntimeError("Google Translation request exhausted retries")

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

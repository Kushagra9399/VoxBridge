"""Assemble finalized ASR text into short, ordered dubbing phrases.

Only Deepgram is_final transcript events are consumed. Interim hypotheses are
intentionally ignored so text that may still change is never spoken twice.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from providers.asr.deepgram_stream import TranscriptEvent

_SENTENCE_ENDINGS = frozenset(".!?。！？।")
_CLOSING_QUOTES = "\"'”’»)]}"


@dataclass(frozen=True)
class FinalizedPhrase:
    """A stable text phrase ready for translation and speech synthesis."""
    text: str
    source_language: str | None
    start_seconds: float
    finalized_at: float


class PhraseAssembler:
    """Convert finalized ASR chunks into bounded, sentence-aware phrases."""

    def __init__(self, max_words: int = 24, max_chars: int = 180) -> None:
        if max_words < 1:
            raise ValueError("max_words must be at least 1")
        if max_chars < 1:
            raise ValueError("max_chars must be at least 1")
        self.max_words = max_words
        self.max_chars = max_chars
        self._words: list[str] = []
        self._source_language: str | None = None
        self._start_seconds = 0.0

    def _begin(self, event: TranscriptEvent, language: str | None) -> None:
        if not self._words:
            self._source_language = language
            self._start_seconds = max(0.0, event.start_seconds)
        elif self._source_language is None and language:
            self._source_language = language

    def _emit(self, finalized_at: float) -> FinalizedPhrase | None:
        if not self._words:
            return None
        phrase = FinalizedPhrase(
            text=" ".join(self._words).strip(),
            source_language=self._source_language,
            start_seconds=self._start_seconds,
            finalized_at=finalized_at,
        )
        self._words.clear()
        self._source_language = None
        self._start_seconds = 0.0
        return phrase

    @staticmethod
    def _is_sentence_end(token: str) -> bool:
        return token.rstrip(_CLOSING_QUOTES).endswith(tuple(_SENTENCE_ENDINGS))

    def add(
        self,
        event: TranscriptEvent,
        finalized_at: float | None = None,
    ) -> list[FinalizedPhrase]:
        """Consume one ASR event and return zero or more completed phrases."""
        if not event.is_final or not event.text.strip():
            return []
        now = time.perf_counter() if finalized_at is None else finalized_at
        language = event.languages[0] if event.languages else None
        emitted: list[FinalizedPhrase] = []

        # Never combine text from different detected languages in one request.
        if (
            self._words and language and self._source_language
            and language != self._source_language
        ):
            previous = self._emit(now)
            if previous:
                emitted.append(previous)

        for token in event.text.split():
            current_text = " ".join(self._words)
            would_exceed_chars = bool(
                self._words and len(current_text) + 1 + len(token) > self.max_chars
            )
            would_exceed_words = len(self._words) >= self.max_words
            if would_exceed_chars or would_exceed_words:
                previous = self._emit(now)
                if previous:
                    emitted.append(previous)

            self._begin(event, language)
            self._words.append(token)
            if self._is_sentence_end(token):
                phrase = self._emit(now)
                if phrase:
                    emitted.append(phrase)

        if event.speech_final:
            phrase = self._emit(now)
            if phrase:
                emitted.append(phrase)
        return emitted

    def flush(self, finalized_at: float | None = None) -> list[FinalizedPhrase]:
        """Flush remaining finalized text at end-of-stream or shutdown."""
        now = time.perf_counter() if finalized_at is None else finalized_at
        phrase = self._emit(now)
        return [phrase] if phrase else []

    @property
    def buffered_text(self) -> str:
        """Expose buffered text for diagnostics and deterministic tests."""
        return " ".join(self._words)

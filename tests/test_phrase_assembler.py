"""Unit tests for finalized ASR phrase assembly."""
import unittest

from providers.asr.deepgram_stream import TranscriptEvent
from providers.asr.phrase_assembler import PhraseAssembler


def event(
    text: str,
    *,
    is_final: bool = True,
    speech_final: bool = False,
    language: str = "hi",
    start: float = 0.0,
) -> TranscriptEvent:
    return TranscriptEvent(
        text=text,
        is_final=is_final,
        speech_final=speech_final,
        start_seconds=start,
        duration_seconds=1.0,
        languages=(language,) if language else (),
    )


class PhraseAssemblerTests(unittest.TestCase):
    def test_ignores_interim_hypotheses(self):
        assembler = PhraseAssembler()
        self.assertEqual(assembler.add(event("नमस्ते दुनिया", is_final=False)), [])
        self.assertEqual(assembler.buffered_text, "")

    def test_emits_at_sentence_boundary_and_keeps_remainder(self):
        assembler = PhraseAssembler()
        phrases = assembler.add(
            event("पहला वाक्य। दूसरा वाक्य", start=2.5), finalized_at=10.0
        )
        self.assertEqual([phrase.text for phrase in phrases], ["पहला वाक्य।"])
        self.assertEqual(assembler.buffered_text, "दूसरा वाक्य")
        self.assertEqual(phrases[0].source_language, "hi")
        self.assertEqual(phrases[0].start_seconds, 2.5)
        self.assertEqual(phrases[0].finalized_at, 10.0)

    def test_speech_final_flushes_incomplete_sentence(self):
        assembler = PhraseAssembler()
        phrases = assembler.add(
            event("यह अधूरा वाक्य है", speech_final=True), finalized_at=12.0
        )
        self.assertEqual([phrase.text for phrase in phrases], ["यह अधूरा वाक्य है"])
        self.assertEqual(assembler.buffered_text, "")

    def test_max_words_bounds_phrase_length(self):
        assembler = PhraseAssembler(max_words=3, max_chars=100)
        phrases = assembler.add(event("one two three four five"))
        self.assertEqual([phrase.text for phrase in phrases], ["one two three"])
        self.assertEqual(assembler.buffered_text, "four five")
        tail = assembler.flush(finalized_at=20.0)
        self.assertEqual([phrase.text for phrase in tail], ["four five"])

    def test_max_characters_flushes_before_adding_next_word(self):
        assembler = PhraseAssembler(max_words=20, max_chars=9)
        phrases = assembler.add(event("12345 67890"))
        self.assertEqual([phrase.text for phrase in phrases], ["12345"])
        self.assertEqual(assembler.buffered_text, "67890")

    def test_language_change_flushes_previous_phrase(self):
        assembler = PhraseAssembler()
        assembler.add(event("hello there", language="en"), finalized_at=1.0)
        phrases = assembler.add(
            event("नमस्ते दुनिया", language="hi", speech_final=True),
            finalized_at=2.0,
        )
        self.assertEqual(
            [phrase.text for phrase in phrases], ["hello there", "नमस्ते दुनिया"]
        )
        self.assertEqual([phrase.source_language for phrase in phrases], ["en", "hi"])

    def test_hindi_sentence_punctuation_flushes(self):
        assembler = PhraseAssembler()
        phrases = assembler.add(
            event("नमस्ते दुनिया।", speech_final=False), finalized_at=3.0
        )
        self.assertEqual([phrase.text for phrase in phrases], ["नमस्ते दुनिया।"])

    def test_empty_or_invalid_limits(self):
        with self.assertRaises(ValueError):
            PhraseAssembler(max_words=0)
        with self.assertRaises(ValueError):
            PhraseAssembler(max_chars=0)


if __name__ == "__main__":
    unittest.main()

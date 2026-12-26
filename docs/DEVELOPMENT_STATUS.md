# VoxBridge Development Status

**Status snapshot:** 26 December 2026  
**Active implementation branch:** `feature/incremental-phrase-dubbing`  
**Previous working integration branch:** `feature/live-dubbing-playback`

This document is the implementation ledger. It distinguishes code that exists, behavior manually exercised during development, work that still needs repeatable validation, and features that remain planned. A feature marked implemented is not automatically production-ready.

## 1. Current working pipeline

The Linux prototype currently connects:

```text
Linux desktop loopback capture
    -> Deepgram Nova-3 multilingual streaming ASR
    -> finalized transcript phrase assembly
    -> Groq translation (Google Cloud Translation optional)
    -> Cartesia Sonic 3.6 WebSocket TTS (raw PCM)
    -> FFplay streaming playback
```

The earlier utterance-based integration was run locally with Hindi speech and English output. The user confirmed that translated audio was audible after the FFplay channel-layout argument was corrected to `-ch_layout mono`. Runs were exercised using both the Ryzen HD Audio monitor (device index 0) and Rockerz 255 Pro+ monitor (device index 1).

The current branch adds incremental **phrase-level dispatch**. It has not yet been locally exercised after this new change.

## 2. Implemented and manually exercised

| Area | Implementation | Evidence / qualification |
|---|---|---|
| Linux loopback capture | `audio/linux_capture.py`, `main.py` | Device enumeration and capture were exercised locally. Device indexes depend on the machine/session. |
| Streaming audio segmentation | `audio/streaming_segmenter.py` and related tests | User reported the tests passed in an earlier development step. |
| Deepgram streaming ASR | `providers/asr/deepgram_stream.py`, `run_live_asr.py` | Live interim/final transcripts were observed, including Hindi. |
| Text translation | `providers/translation/groq.py`, `providers/translation/google_cloud.py`, `run_live_translation.py` | Hindi-to-English Groq translation was exercised locally. Groq model must be a chat model, not an ASR model. |
| Cartesia HTTP TTS | `providers/tts/cartesia.py`, `run_cartesia_tts_test.py` | A live Hindi TTS request succeeded; an MP3 was saved and provider latency was reported. |
| Cartesia streaming TTS | `providers/tts/cartesia_stream.py` | WebSocket raw-PCM client and mocked tests exist. The live integrated run used streaming output. |
| FFplay PCM playback | `audio/streaming_playback.py` | Audible playback was confirmed locally. FFplay 8.1.2 required `-ch_layout mono`; do not revert this to `-ac` / `-channels` without retesting. |
| End-to-end live dubbing prototype | `run_live_dubbing.py` on `feature/live-dubbing-playback` | User confirmed translated audio could be heard. Earlier utterance-based runs reported roughly 35.8–38.7 seconds after ASR finalization for long utterances; this is not a pure speech-to-audio latency metric. |

## 3. Added on this branch: phrase-level dubbing

### Code

- `providers/asr/phrase_assembler.py`
  - Consumes only finalized ASR events; interim hypotheses are ignored.
  - Emits on sentence punctuation, configured word/character limits, or Deepgram's `speech_final` flag.
  - Flushes buffered trailing text at stream end.
  - Carries source language, Deepgram audio start offset, and local finalization time.
  - Separates buffered text when detected source language changes.
- `tests/test_phrase_assembler.py`
  - Covers interim suppression, punctuation, trailing fragment flush, word/character limits, language changes, Hindi danda punctuation, and invalid limits.
- `run_live_dubbing.py`
  - Uses `PhraseAssembler` instead of waiting for a whole `speech_final` utterance before dispatch.
  - Retains a bounded FIFO queue and a single sequential worker, so TTS phrases do not overlap and phrase order is preserved.
  - Adds CLI controls: `--phrase-max-words`, `--phrase-max-chars`, and `--queue-size`.

### Current default phrase limits

| Setting | Default |
|---|---:|
| Maximum words per phrase | 24 |
| Maximum characters per phrase | 180 |
| Queue capacity | 8 phrases |
| Deepgram endpointing | 400 ms |

These are starting values for testing, not tuned production values.

### Timing diagnostics

The runner now reports:
- Approximate ASR phrase-finalization time from the phrase's Deepgram audio start offset.
- Queue wait.
- Translation duration and cache hit/miss.
- Cartesia time to first chunk.
- Time until the first chunk is submitted to FFplay.
- Total TTS streaming plus pipe-write duration.

**Measurement limitation:** "Submitted to FFplay" is not the same as the moment sound becomes audible. FFplay and the operating system may buffer audio. The ASR phrase-finalization estimate also depends on mapping Deepgram's session-relative audio offset to the local stream start; it is approximate, not sample-accurate. Capture-to-finalization and actual audible onset still need dedicated measurement.

## 4. Known limitations

1. **Not sub-second dubbing.** The ASR provider must still finalize stable text; translation currently returns a complete translated phrase before TTS starts.
2. **Phrase splitting is punctuation/size based.** It is not semantic translation segmentation and may split at imperfect linguistic boundaries.
3. **Sequential processing favors correctness.** One worker preserves order and avoids overlapping audio, but a slow translation/TTS request delays later phrases.
4. **Queue backpressure can pause ASR event consumption.** The queue is bounded to control memory; sustained provider slowness needs explicit monitoring and a deliberate overload policy.
5. **Original audio is not automatically muted.** Generic loopback capture hears audio already rendered by the desktop. It does not control the source application's volume or access future audio.
6. **No true predictive mode yet.** Predictive dubbing requires decoding upcoming media and scheduling against its playback clock.
7. **No automatic speaker diarization or voice assignment.** Current Cartesia playback uses one configured voice ID. Voice identity preservation is not implemented end-to-end.
8. **Linux-first prototype.** Windows WASAPI capture, desktop UI, packaging, and production lifecycle management are pending.
9. **Cloud provider limits and costs apply.** API rate limits, network variation, and provider availability affect latency and reliability.

## 5. Validation still required on this branch

Run from the project root with the project virtual environment activated:

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Then run a short live test (ensure the local `.env` contains the required keys):

```bash
python run_live_dubbing.py \
  --device-index 1 \
  --duration 60 \
  --language-hint hi
```

Repeat with device index 0 if that is the intended monitor source:

```bash
python run_live_dubbing.py \
  --device-index 0 \
  --duration 60 \
  --language-hint hi
```

Check:
- A finalized sentence is translated and spoken before the whole Deepgram utterance ends, when punctuation is emitted in an earlier finalized result.
- Interim hypotheses never trigger translation or TTS.
- Multiple phrases remain in order and do not overlap.
- A trailing fragment is flushed at end of stream.
- Hindi danda and English punctuation trigger phrase boundaries.
- Queue size remains bounded under slow network conditions.
- FFplay output remains audible and does not feed back into the capture path.

The automated tests have been added to the branch but have **not been executed in this GitHub editing session**. Run the commands above locally before treating this milestone as verified.

## 6. Roadmap: pending work

### Priority 1 — Validate and stabilize phrase-level live dubbing
- Run the full unit test suite and fix regressions.
- Perform live Hindi, English, and mixed-language tests.
- Tune phrase limits using actual speech samples.
- Add queue depth / queue saturation metrics.
- Decide on a bounded overload policy without silently dropping finalized speech.
- Add robust shutdown and provider reconnect handling.
- Verify Cartesia WebSocket context/event handling for sequential requests.

### Priority 2 — Accurate latency and audio observability
- Timestamp capture blocks with a local monotonic clock.
- Map ASR session offsets to capture timestamps with a measured stream origin.
- Report capture-to-final, final-to-translation, translation, TTS-first-chunk, and first-submit separately.
- Measure audible onset using loopback/output capture or an external measurement method.
- Track phrase duration, generated PCM duration, queue depth, RAM, and CPU.

### Priority 3 — Better live dubbing experience
- Introduce a phrase stabilizer with a short configurable holdback where punctuation is absent.
- Improve sentence segmentation for abbreviations, decimals, and multilingual punctuation.
- Add source/translated subtitles and a latency overlay.
- Add configurable translated/original volume and source muting where the OS/audio routing permits.
- Evaluate whether translation can be streamed safely without revising already-spoken text.

### Priority 4 — Predictive dubbing for prerecorded media
- Add FFmpeg media decoding.
- Read future audio before its scheduled playback time.
- Preserve source media timestamps.
- Precompute ASR, translation, and TTS.
- Add a timestamped playback scheduler and drift correction.
- Define late-segment fallback behavior.

### Priority 5 — Speaker identity and voice profiles
- Add diarization and stable session speaker IDs.
- Map speakers to explicitly authorized voice profiles.
- Handle unknown speakers and voice-provider failures.
- Evaluate voice similarity and pronunciation per language.

### Priority 6 — Productization
- Add a desktop UI (planned PySide6).
- Implement Windows WASAPI loopback capture.
- Add settings, diagnostics, provider configuration, and secure credential handling.
- Package and test Linux/Windows builds.
- Measure the <500 MB additional RAM target on representative hardware.

## 7. Project status at a glance

| Workstream | Status |
|---|---|
| Linux loopback capture | Implemented; locally exercised |
| VAD / streaming segmentation | Implemented; earlier tests reported passing |
| Deepgram streaming ASR | Implemented; live transcription exercised |
| Groq / Google translation adapters | Implemented; Groq Hindi-to-English exercised |
| Cartesia HTTP TTS | Implemented; live MP3 generation exercised |
| Cartesia WebSocket TTS | Implemented; integrated streaming path exercised |
| FFplay streaming PCM playback | Implemented; audible playback confirmed |
| Utterance-level live dubbing | Implemented; user-confirmed audible integration |
| Phrase-level incremental dispatch | Implemented on this branch; local validation pending |
| Latency instrumentation | Partial; audible onset and accurate capture mapping pending |
| Automatic speaker diarization / voice mapping | Pending |
| Predictive prerecorded-media dubbing | Pending |
| Playback synchronization / drift correction | Pending |
| Desktop UI | Pending |
| Windows support | Pending |
| Production hardening / packaging | Pending |

## 8. Definition of done for the current milestone

Phrase-level live dubbing is ready to move beyond prototype status only when:
- The full test suite passes locally.
- Live tests demonstrate earlier dispatch than utterance-final mode on multi-sentence speech.
- No interim text is spoken.
- Phrase order is preserved with no overlapping playback.
- End-of-stream fragments are not lost.
- Queue growth remains bounded in sustained tests.
- Latency metrics clearly distinguish estimated capture/finalization, provider processing, FFplay submission, and actual audible output.

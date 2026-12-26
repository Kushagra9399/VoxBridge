# VoxBridge

### Real-Time Desktop Audio Translation with Predictive Dubbing and Voice Identity Preservation

VoxBridge is a lightweight, cloud-assisted desktop audio translation application designed to translate spoken audio from desktop applications into another language while preserving the original speaker's voice identity as closely as supported by the voice synthesis technology.

The application is designed for videos, movies, online meetings, educational content, presentations, games, and other desktop audio sources.

Unlike conventional subtitle-based translation tools, VoxBridge aims to generate translated speech and play it alongside the original media, with synchronization and speaker-aware voice generation.

The initial target output language is **English**.

---

## 1. Problem Statement

People regularly consume audio and video content in languages they do not understand. Existing solutions often rely on subtitles, generic synthetic voices, or video-upload workflows.

These approaches have several limitations:

- Subtitles require users to continuously read instead of listening.
- Generic AI voices do not preserve the identity of the original speaker.
- Uploaded-video dubbing workflows are unsuitable for immediate desktop audio translation.
- Live translation pipelines can introduce noticeable delays.
- Processing large audio models locally can consume significant RAM and CPU resources.
- Translating prerecorded content without considering media timestamps can cause translated dialogue to play out of sync.

VoxBridge aims to address these limitations through a hybrid local-cloud architecture.

## 2. Proposed Solution

VoxBridge captures audio from the desktop, identifies speech, transcribes it, translates the recognized text, and generates speech using a speaker-specific voice profile.

The application separates lightweight local processing from cloud-based AI processing.

**Local responsibilities:**
- Desktop audio capture.
- Audio buffering and segmentation.
- Voice activity detection.
- Timestamp management.
- Playback scheduling.
- Audio synchronization.
- Temporary caching and session management.

**Cloud responsibilities:**
- Speech recognition.
- Language identification.
- Translation.
- Speaker-aware voice synthesis.

The objective is to avoid running large neural models locally while keeping desktop resource consumption low.

## 3. Core Features

### 3.1 Real-Time Desktop Audio Translation

VoxBridge captures audio already being played by the desktop and processes it incrementally.

The pipeline is:

1. Capture desktop audio.
2. Detect speech and separate speech segments.
3. Send audio to a cloud speech recognition service.
4. Receive recognized text, language information, timestamps, and speaker information where available.
5. Translate finalized speech into English.
6. Generate translated audio.
7. Schedule the generated speech for playback.

The application should support audio originating from browsers, video players, meetings, games, and other desktop applications, subject to operating-system capture permissions and audio-routing limitations.

### 3.2 Predictive Dubbing for Prerecorded Media

Predictive dubbing is designed for local prerecorded media files.

Instead of waiting for each spoken sentence to finish before processing it, VoxBridge can decode upcoming media audio ahead of playback.

The workflow:

1. Open a local media file.
2. Decode upcoming audio using FFmpeg.
3. Analyze the audio before its scheduled playback time.
4. Transcribe and translate upcoming speech.
5. Generate speaker-specific translated audio.
6. Store generated audio in a timestamped playback buffer.
7. Play the translated speech at the appropriate media timestamp.

This approach provides processing time before the corresponding scene reaches the playback position.

**Important:** Predictive dubbing requires access to upcoming media audio and control over the playback timeline. Generic desktop loopback capture cannot access future audio that has not yet been played.

For accurate synchronization, VoxBridge should eventually control or coordinate the media player's playback clock.

### 3.3 Speaker Voice Identity Preservation

A major objective is to retain the recognizable voice characteristics of the original speaker across languages.

The proposed approach:

- Identify speakers using available speaker diarization information.
- Associate each speaker with a persistent session-level speaker identifier.
- Enroll an authorized voice reference recording.
- Create or configure a corresponding voice profile.
- Reuse that voice profile for subsequent translated speech.
- Use a fallback voice if a suitable authorized profile is unavailable.

Voice profiles should be created once and reused rather than cloning the voice for every sentence.

Voice cloning must only be used with appropriate speaker consent and rights to the reference recordings.

Voice similarity is a target to evaluate, not a guaranteed result. Different languages, pronunciation, emotional delivery, and provider limitations can affect similarity.

### 3.4 Lightweight Local Processing

VoxBridge is designed to avoid running large local speech recognition, translation, or voice generation models.

The initial application should use:

- Lightweight audio capture.
- WebRTC Voice Activity Detection.
- Small bounded audio buffers.
- Asynchronous network requests.
- Cloud-based speech recognition.
- Cloud-based translation.
- Cloud-based text-to-speech.

The initial target is **less than 500 MB of additional application RAM**, excluding the operating system, media player, and other running applications.

This is a performance target that must be measured on actual hardware.

### 3.5 Translation and Language Handling

The initial target language is English.

The architecture should support adding more target languages later without changing the audio capture and playback subsystems.

Translation should account for:

- Sentence boundaries.
- Names and technical terms.
- Common terminology through translation glossaries.
- Code-switching where supported by the recognition provider.
- Translation caching for repeated phrases.

The initial implementation will use dedicated translation services rather than general-purpose LLM calls.

---

## 4. Two Operating Modes

VoxBridge will have two primary operating modes.

### Mode A: Predictive Dubbing

**Target:** Local prerecorded videos and audio files.

Features:
- Decode media ahead of playback.
- Process upcoming speech.
- Translate before the original dialogue reaches its playback position.
- Generate translated speech using speaker-specific profiles.
- Schedule audio against the media timeline.
- Maintain synchronization between video and translated speech.

Initial predictive lookahead target: 5–10 seconds.

If processing is not completed in time, the scheduler must use a defined fallback strategy rather than playing dialogue against the wrong scene.

### Mode B: Live Desktop Translation

**Target:** YouTube, online meetings, games, live streams, and other desktop audio.

Features:
- Capture currently rendered desktop audio.
- Process incoming audio incrementally.
- Recognize speech.
- Translate finalized utterances.
- Generate translated speech.
- Play translated audio using a configurable delay buffer.

Unlike predictive dubbing, generic desktop loopback cannot look ahead into future audio.

The initial live translation delay target is 1–3 seconds where feasible. Actual latency will depend on speech segmentation, network conditions, provider response times, and audio playback.

---

## 5. System Architecture

### High-Level Pipeline

```text
                  AUDIO SOURCE
                       |
            +----------+----------+
            |                     |
       LIVE AUDIO            LOCAL MEDIA
            |                     |
      Desktop Capture         FFmpeg Decode
            |                     |
            +----------+----------+
                       |
                PCM Audio Buffer
                       |
                Voice Activity
                  Detection
                       |
                Audio Segmenter
                       |
                Timestamp Manager
                       |
                Cloud Speech API
                       |
               Transcription Result
                       |
             Language / Speaker Info
                       |
              Translation Service
                       |
                Translated Text
                       |
             Speaker Voice Resolver
                       |
                Cloud TTS API
                       |
               Generated Audio
                       |
              Playback Scheduler
                       |
              Timestamped Buffer
                       |
                 Audio Output
```

### Component Responsibilities

| Component | Responsibility |
|---|---|
| Audio Source | Capture or decode incoming audio |
| VAD | Detect speech and silence |
| Segmenter | Divide audio into manageable speech segments |
| ASR | Convert speech into text |
| Speaker Manager | Maintain speaker-to-voice mapping |
| Translation | Translate recognized text |
| TTS | Generate translated speech |
| Scheduler | Schedule generated audio |
| Playback | Play translated speech |
| Synchronization | Align output with the media timeline |
| Cache | Reuse eligible results and reduce repeated processing |

---

## 6. Technology Stack

The initial technology stack prioritizes low resource consumption, modularity, and minimal dependencies.

| Area | Technology | Purpose |
|---|---|---|
| Programming language | Python 3.11 | Main application |
| Audio capture | SoundCard | Linux desktop audio capture through PulseAudio-compatible sources |
| Linux audio server | PipeWire / PulseAudio | Desktop audio routing |
| Audio processing | NumPy | PCM processing |
| Voice detection | WebRTC VAD | Lightweight speech detection |
| Speech recognition | Deepgram Nova-3 Multilingual | Cloud speech-to-text |
| Translation | Groq text model (default), Google Cloud Translation (optional) | Translate finalized ASR text |
| Voice synthesis | Cartesia Sonic 3.6 (current), ElevenLabs (optional) | Generate audio from translated text |
| Media decoding | FFmpeg | Prerecorded media processing |
| Networking | HTTPX / WebSockets | Cloud communication |
| Concurrency | asyncio + threads | Non-blocking processing |
| Local storage | SQLite | Settings and metadata |
| Resource monitoring | psutil | RAM and CPU measurement |
| Future desktop UI | PySide6 | Desktop interface |
| Future packaging | PyInstaller | Desktop executable |

These providers are initial candidates. They should be evaluated for language coverage, voice quality, latency, cost, licensing, and commercial terms before product release.

### Why Not Run Large Models Locally?

Local neural models can significantly increase:
- RAM consumption.
- CPU/GPU utilization.
- Installation size.
- Startup time.
- Hardware requirements.

VoxBridge therefore uses local processing for audio capture and coordination while delegating computationally expensive AI tasks to cloud providers.

---

## 7. Linux-First Development Strategy

Development and initial testing will take place on Linux.

The first implementation will use a platform-independent audio source interface.

### Linux Audio Capture

The Linux implementation will capture desktop output through a monitor source exposed by PulseAudio or PipeWire's PulseAudio compatibility layer.

The initial adapter will be:

`LinuxMonitorSource`

It will:
- Enumerate available audio devices.
- Identify monitor sources.
- Allow selection of the desired desktop output.
- Capture PCM audio.
- Provide audio chunks to the processing pipeline.
- Attach sample positions or timestamps.
- Stop and release capture resources cleanly.

SoundCard will be used for the initial prototype. If its behavior is insufficient on a particular PipeWire setup, a different backend can be implemented without changing the cloud processing pipeline.

### Future Windows Support

Windows support will be implemented through a separate adapter:

`WindowsWasapiSource`

It will use WASAPI loopback capture.

The application-level interface will remain the same:

```python
class AudioSource:
    def start(self):
        raise NotImplementedError

    def read(self):
        raise NotImplementedError

    def stop(self):
        raise NotImplementedError
```

Linux and Windows implementations will satisfy this interface.

This keeps operating-system-specific audio code isolated from the translation engine.

---

## 8. Project Structure

The project will be built incrementally. Not every directory needs to be created in the first phase.

```text
VoxBridge/
│
├── main.py
├── config.py
├── requirements.txt
├── .env
├── .gitignore
├── README.md
│
├── audio/
│   ├── __init__.py
│   ├── source.py
│   ├── linux_capture.py
│   ├── media_source.py
│   ├── vad.py
│   ├── segmenter.py
│   ├── playback.py
│   └── mixer.py
│
├── speech/
│   ├── __init__.py
│   ├── asr.py
│   ├── translation.py
│   ├── speaker_manager.py
│   ├── voice_profiles.py
│   └── tts.py
│
├── engine/
│   ├── __init__.py
│   ├── pipeline.py
│   ├── live_pipeline.py
│   ├── dubbing_pipeline.py
│   ├── scheduler.py
│   ├── buffer.py
│   └── synchronization.py
│
├── providers/
│   ├── __init__.py
│   ├── deepgram.py
│   ├── google_translate.py
│   └── elevenlabs.py
│
├── storage/
│   ├── __init__.py
│   ├── database.py
│   ├── cache.py
│   └── profiles.py
│
├── ui/
│   ├── __init__.py
│   ├── main_window.py
│   ├── settings.py
│   └── subtitles.py
│
└── tests/
    ├── test_audio_capture.py
    ├── test_vad.py
    ├── test_segmenter.py
    ├── test_translation.py
    ├── test_scheduler.py
    └── test_audio_sync.py
```

### Design Principle

Each subsystem should be independently testable.

For example:
- Audio capture should work without cloud credentials.
- VAD should work with a prerecorded WAV file.
- Translation should accept text without requiring audio capture.
- TTS should accept text and a voice profile.
- The scheduler should be testable using simulated timestamps.

This prevents cloud API failures from blocking local development.

---

## 9. Data Flow and Internal Contracts

The internal pipeline will use structured data objects instead of passing unorganized dictionaries between components.

### AudioSegment

Represents an incoming audio segment.

```python
AudioSegment:
    segment_id
    source_id
    start_sample
    end_sample
    sample_rate
    channels
    audio_data
    is_final
```

### Transcript

Represents the recognized speech.

```python
Transcript:
    segment_id
    text
    source_language
    speaker_id
    start_ms
    end_ms
    confidence
```

### TranslatedSegment

Represents translated text.

```python
TranslatedSegment:
    segment_id
    speaker_id
    source_text
    translated_text
    target_language
    start_ms
    end_ms
```

### GeneratedAudio

Represents generated speech.

```python
GeneratedAudio:
    segment_id
    speaker_id
    audio_data
    sample_rate
    duration_ms
    generation_latency_ms
    status
```

### Timestamp Design

Internal synchronization should use integer sample positions as the primary timeline wherever possible.

Milliseconds can be used at provider and reporting boundaries.

Floating-point seconds should not be used as the primary synchronization key because accumulated rounding errors can make precise scheduling harder.

---

## 10. Processing and Concurrency Strategy

VoxBridge will use asynchronous processing with bounded queues.

The application must avoid creating a new thread for every utterance.

Initial concurrency design:

- One audio capture thread.
- One audio playback thread.
- One asyncio event loop.
- One lightweight VAD worker.
- One active streaming ASR connection per source.
- A limited number of translation requests.
- A limited number of TTS requests.

### Initial Queue Limits

| Queue | Initial Capacity |
|---|---:|
| Capture buffer | 2 seconds |
| VAD segments | 5 |
| ASR results | 5 |
| Translation requests | 3 |
| TTS requests | 2 |
| Playback buffer | 10 seconds |

These values are initial engineering parameters, not fixed production limits.

### Backpressure

When a queue becomes full:
- Prevent unbounded memory growth.
- Prioritize finalized speech over obsolete interim hypotheses.
- Avoid duplicate translation requests.
- Avoid silently dropping scheduled prerecorded segments.
- Record processing delays and queue saturation.

The live and predictive pipelines may use different scheduling policies.

---

## 11. Latency Optimization

VoxBridge will optimize perceived latency rather than claim zero latency.

Potential optimizations:

1. Detect speech locally instead of sending continuous silence.
2. Stream audio to ASR rather than waiting for an entire recording.
3. Process finalized utterances immediately.
4. Avoid repeated translation of interim transcripts.
5. Cache eligible repeated translations.
6. Reuse voice profiles.
7. Stream TTS output where supported.
8. Run independent segments concurrently while preserving playback order.
9. Use bounded queues.
10. Preprocess future media audio in predictive mode.

### Predictive Processing

For prerecorded content, the application should attempt to generate translated speech before the corresponding scene reaches the playback position.

For live desktop audio, the application will use incremental streaming and a configurable delay buffer.

The two modes must not share an incorrect assumption about future audio availability.

---

## 12. Memory and Resource Budget

The target is less than 500 MB of additional application RAM.

Initial estimates:

| Component | Estimated RAM |
|---|---:|
| Python application | 60–120 MB |
| Audio libraries | 20–50 MB |
| NumPy and buffers | 20–50 MB |
| VAD | 10–30 MB |
| Network clients and queues | 10–30 MB |
| Future desktop UI | 30–70 MB |
| **Estimated total** | **150–350 MB** |

These are planning estimates, not measured results. Actual usage will be recorded using psutil on the development machine.

The budget excludes the operating system, media player, and other desktop applications.

No local neural speech or translation models will be installed in the initial version.

---

## 13. Installation and Setup

### Prerequisites

- Linux desktop environment.
- Python 3.11.
- pip.
- A working PipeWire or PulseAudio audio system.
- Internet connectivity for cloud AI services.
- FFmpeg for the future prerecorded-media phase.

Check the Python version:

```bash
python3.11 --version
```

Check the audio server:

```bash
pactl info
```

List available audio sources:

```bash
pactl list short sources
```

Look for monitor sources associated with the active output device.

For PipeWire systems, the PulseAudio compatibility service should expose compatible sources.

### Clone or Create the Project

```bash
mkdir VoxBridge
cd VoxBridge
```

### Create a Virtual Environment

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

Upgrade pip:

```bash
python -m pip install --upgrade pip
```

### Install Initial Dependencies

The first phase requires only:

```bash
pip install numpy soundcard webrtcvad-wheels psutil python-dotenv
```

Do not install the cloud provider SDKs, PySide6, PyTorch, Transformers, or large local speech models during the audio foundation phase.

### Initial requirements.txt

```text
numpy
soundcard
webrtcvad-wheels
psutil
python-dotenv
```

Exact dependency versions should be pinned after the first successful environment test.

---

## 14. Environment Configuration

Create a `.env` file for local development.

```env
APP_NAME=VoxBridge
APP_ENV=development

SOURCE_LANGUAGE=auto
TARGET_LANGUAGE=en

AUDIO_SAMPLE_RATE=16000
AUDIO_CHANNELS=1

ENABLE_VAD=true
ENABLE_CACHING=true

DEEPGRAM_API_KEY=
GOOGLE_TRANSLATE_API_KEY=
ELEVENLABS_API_KEY=
```

Provider credentials should be added only when their respective integration phases begin.

Never commit `.env` or permanent API keys to Git.

For a production desktop application, permanent provider credentials must not be embedded in the packaged executable. Use appropriate short-lived credentials or a minimal backend for credential issuance and billing control.

---

## 15. Development Roadmap

Development will proceed in phases so that each subsystem can be validated before adding more complexity.

### Phase 1 — Linux Audio Foundation

**Objective:** Capture desktop audio reliably.

Tasks:
- Implement the AudioSource interface.
- Implement LinuxMonitorSource.
- Enumerate available audio devices.
- Identify monitor sources.
- Select an output monitor.
- Capture PCM audio.
- Implement WebRTC VAD with valid 10/20/30 ms frames.
- Implement offline and streaming speech segmentation.
- Attach sample-based timestamps to streaming segments.
- Capture desktop audio in bounded 100 ms blocks.
- Save emitted live speech segments as WAV for verification.
- Monitor RAM usage during capture.

Acceptance criteria:
- Stable 10-minute desktop audio capture.
- No unbounded memory growth.
- No corrupted audio segments.
- Correct capture device selection.
- Reliable start and stop behavior.

### Phase 2 — Cloud Speech Recognition

**Objective:** Convert captured speech into text.

Current implementation on `feature/streaming-audio-foundation`: a direct Deepgram Nova-3 multilingual WebSocket client, live Linux loopback runner, transcript event normalization, and deterministic provider tests. Requires a user-supplied Deepgram API key and a live integration test.

Tasks:
- Integrate Deepgram streaming ASR.
- Send audio incrementally.
- Handle interim and final transcripts.
- Extract language information.
- Capture timestamps.
- Add error handling and reconnect logic.

Acceptance criteria:
- Correct transcript structure.
- No duplicate processing of finalized utterances.
- Tested with multiple source languages.
- Measured recognition latency.

### Phase 3 — Translation

**Objective:** Translate recognized speech into English.

Tasks:
- Integrate Google Cloud Translation NMT.
- Translate finalized utterances.
- Add glossary support.
- Add translation caching.
- Handle names and technical terminology.
- Record translation latency and errors.

Acceptance criteria:
- Reliable translation requests.
- No duplicate requests for the same finalized segment.
- Correct association between source and translated segments.

### Phase 4 — Text-to-Speech Foundation (current)

**Objective:** Convert translated text into playable audio using a configured Cartesia Sonic voice.

Implemented on `feature/cartesia-tts`:
- Async HTTPX client for Cartesia's `/tts/bytes` endpoint.
- Configurable voice ID, model, language and MP3 output format.
- Shared `GeneratedSpeech` result model across Cartesia and ElevenLabs.
- MP3 response bytes plus generation latency metadata.
- Input validation and readable provider errors.
- A smoke-test runner and mocked provider tests that do not consume API credits.
- ElevenLabs remains available as an optional alternative.

Not implemented yet:
- Automatic speaker diarization and speaker-to-voice mapping.
- Voice enrollment or cloning workflows.
- Streaming TTS playback, audio decoding/mixing and synchronization.

Acceptance criteria:
- Mocked tests pass.
- A live API request generates a valid audio file.
- The generated file plays correctly on the development machine.
- TTS latency and usage are recorded for a known text sample.

### Phase 5 — Predictive Dubbing

**Objective:** Translate local prerecorded media ahead of playback.

Tasks:
- Integrate FFmpeg.
- Decode upcoming audio.
- Maintain media timestamps.
- Implement lookahead processing.
- Generate translated speech ahead of playback.
- Implement a timestamped audio buffer.
- Coordinate playback with the media clock.
- Handle late and failed requests.

Acceptance criteria:
- Correct segment ordering.
- Initial 5–10 second lookahead.
- Initial synchronization error target within 250 ms.
- No dialogue played against the wrong scene during controlled tests.

### Phase 6 — Live Desktop Translation

**Objective:** Reuse the processing pipeline for live desktop audio.

Tasks:
- Connect Linux desktop capture to the cloud pipeline.
- Implement incremental translation.
- Add a configurable playback delay.
- Implement translated audio playback.
- Add subtitles for debugging.
- Add pass-through and volume controls where supported.

Acceptance criteria:
- Continuous playback without unbounded queue growth.
- Initial live delay target of 1–3 seconds where feasible.
- No unintended segment reordering.
- Measured playback continuity.

### Phase 7 — Desktop Interface

**Objective:** Build a user-friendly desktop application.

Planned features:
- Select audio source.
- Select source and target languages.
- Start and stop translation.
- Choose live or predictive mode.
- Manage authorized voice profiles.
- Configure playback delay.
- Display translated subtitles.
- Show connection and processing status.
- Monitor memory and latency.

Technology: PySide6.

### Phase 8 — Windows Support

**Objective:** Add Windows desktop audio capture.

Tasks:
- Implement WindowsWasapiSource.
- Reuse the existing AudioSource interface.
- Test device enumeration.
- Test loopback capture.
- Validate playback and audio routing.
- Test packaged Windows builds.

The translation, speaker, TTS, and scheduling layers should remain platform-independent wherever possible.

---

## 16. Performance Targets

| Metric | Initial Target |
|---|---:|
| Additional application RAM | Under 500 MB |
| Live translation delay | 1–3 seconds where feasible |
| Predictive lookahead | 5–10 seconds |
| Initial sync error target | Within 250 ms |
| Local neural model RAM | 0 MB |
| Controlled two-speaker swaps | 0 |
| Final transcript duplication | 0 |

These are development targets, not guaranteed performance claims.

Every target must be validated using repeatable tests and recorded measurements.

---

## 17. Error Handling and Reliability

The system must handle:

- Network interruptions.
- API rate limits.
- Cloud provider timeouts.
- Invalid or incomplete transcripts.
- Missing voice profiles.
- Empty speech segments.
- Audio device disconnections.
- Playback buffer underflow.
- TTS generation failures.
- Translation failures.

A failure in one utterance should not crash the entire application.

For predictive dubbing, a late segment must not be played at an incorrect timestamp.

For live translation, the application should expose the delay and failure state rather than silently presenting stale translated speech as current.

---

## 18. Privacy and Security

VoxBridge processes desktop audio, which may contain private conversations or sensitive information.

The application should follow these principles:

- Inform users when audio is sent to cloud providers.
- Do not persist raw audio by default.
- Keep temporary audio buffers bounded.
- Provide an option to disable persistent caching.
- Store configuration and voice mappings locally.
- Use encrypted network connections.
- Keep API credentials outside source control.
- Delete temporary files when no longer required.
- Require appropriate consent for voice enrollment and cloning.

Users should also consider the permissions and data retention policies of each cloud provider.

---

## 19. Initial Testing Strategy

Testing will begin with small, independently verifiable components.

### Audio Capture Tests

- Capture desktop audio.
- Capture silence.
- Capture speech.
- Change the output device.
- Disconnect and reconnect the audio device.
- Run continuous capture for 10 minutes.
- Measure RAM and CPU usage.

### VAD Tests

- Detect speech.
- Detect silence.
- Avoid clipping initial words.
- Avoid generating excessive tiny segments.
- Verify segment timestamps.

### ASR Tests

- Hindi speech.
- English speech.
- Mixed Hindi-English speech.
- Other supported languages.
- Multiple speakers.

### Translation Tests

- Short sentences.
- Long sentences.
- Names.
- Technical terms.
- Repeated phrases.
- Mixed-language sentences.

### TTS Tests

- One speaker.
- Two speakers.
- Voice profile reuse.
- Different sentence lengths.
- Pronunciation and voice similarity.

### Synchronization Tests

- Short prerecorded media.
- Long prerecorded media.
- Multiple consecutive utterances.
- Delayed cloud responses.
- Failed TTS generation.
- Playback buffer underflow.

---

## 20. Git and Project Hygiene

Recommended `.gitignore`:

```gitignore
.venv/
.env
__pycache__/
*.pyc
*.log
cache/
temp/
*.wav
*.mp3
dist/
build/
```

Suggested commit progression:

```text
Initial project structure
Linux audio capture implementation
Audio device enumeration
VAD integration
Audio segmentation and timestamps
Resource monitoring
Cloud ASR integration
Translation integration
Speaker management
TTS integration
Predictive dubbing scheduler
Live translation pipeline
Desktop interface
Windows WASAPI support
```

---

## 21. Current Development Status

| Feature | Status |
|---|---|
| Product architecture | Planned |
| Linux audio capture | Implemented; manual device test passed |
| Offline audio segmentation | Implemented; manual WAV test passed |
| Streaming VAD segmenter | Implemented; automated tests added |
| Live streaming capture test | Added; awaiting local run |
| Deepgram streaming ASR client | Implemented; unit tests added, live API test pending |
| Translation | Implemented; local live Hindi-to-English text translation manually verified |
| Cartesia TTS client | HTTP MP3 generation and WebSocket raw-PCM streaming implemented; live HTTP TTS request and integrated playback exercised |
| ElevenLabs TTS client | Retained as an optional provider; live API test pending |\n| Speaker management / voice mapping | Planned |
| Voice synthesis | Single configured Cartesia voice used in the live playback prototype; automatic speaker-specific voice resolution is pending |
| Predictive dubbing | Planned |
| Live desktop translated-audio playback | Utterance-based integration manually exercised; phrase-level dispatch added on `feature/incremental-phrase-dubbing`, validation pending |
| Playback synchronization | Planned |
| Desktop UI | Planned |
| Windows support | Future phase |

The audio foundation, streaming VAD, Deepgram streaming ASR and Groq text translation have been exercised locally; the user has confirmed a live Hindi-to-English translation run. The Cartesia HTTP provider and WebSocket streaming client are implemented. `run_live_dubbing.py` connects Deepgram ASR, Groq/Google translation, Cartesia streaming TTS, and FFplay raw-PCM playback on Linux. Mocked tests are included; the integrated live run and latency measurements still require local validation.

---

## 22. Long-Term Vision

VoxBridge aims to become a desktop-first translation and dubbing system that makes multilingual audio content easier to consume.

The long-term direction includes:

- Real-time desktop audio translation.
- Predictive dubbing for prerecorded media.
- Speaker-aware voice preservation.
- Better synchronization between original media and translated speech.
- Multiple target languages.
- Configurable voice profiles.
- Lightweight desktop resource consumption.
- Linux and Windows support.
- A modular architecture that allows AI providers to be replaced without rewriting the application.

**Core principle:** Keep local processing lightweight, use specialized cloud AI services, preserve speaker identity where authorized and technically feasible, and synchronize translated speech with the original media timeline.


### Test live Deepgram transcription

Install the updated dependencies and copy the example environment file:

```bash
pip install -r requirements.txt
cp .env.example .env
```

Add your own key to `.env` as `DEEPGRAM_API_KEY=...`. Do not commit `.env`.

Run deterministic tests without an API key:

```bash
python -m unittest discover -s tests -v
```

Run a one-minute live transcription session:

```bash
python run_live_asr.py --device-index 0 --duration 60
```

For Hindi/English language hints, use the multilingual model's hint parameters:

```bash
python run_live_asr.py --device-index 0 --duration 60 --language-hint hi --language-hint en
```

The client streams 16 kHz mono signed PCM16 audio continuously, displays interim and final chunks, and combines final chunks until Deepgram signals an utterance boundary. Provider behavior and supported language hints are subject to Deepgram's current API documentation.


### Phase 3 — Live text translation

The live translation runner uses Groq by default through its OpenAI-compatible chat completions API. The model is configurable with `GROQ_MODEL`. Google Cloud Translation Basic v2 remains available as an optional provider selected by `TRANSLATION_PROVIDER=google`.

Configure your local `.env`:

```env
DEEPGRAM_API_KEY=your_deepgram_key

TRANSLATION_PROVIDER=groq
GROQ_API_KEY=your_groq_key
GROQ_MODEL=openai/gpt-oss-120b
TARGET_LANGUAGE=en

# Optional alternative:
# TRANSLATION_PROVIDER=google
# GOOGLE_TRANSLATE_API_KEY=your_google_translation_key
```

Groq model availability and limits depend on your account; check the [Groq model documentation](https://console.groq.com/docs/models) and [chat completions API](https://console.groq.com/docs/api-reference#chat-create). Google Cloud Translation requires its API to be enabled and billing configured.

Run tests and live translation:

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python run_live_translation.py --device-index 0 --duration 60 --language-hint hi
```

To use Google instead, set `TRANSLATION_PROVIDER=google` and provide `GOOGLE_TRANSLATE_API_KEY`. The runner translates finalized ASR utterances and prints text; it does not yet generate or play translated speech.


### Phase 4 — ElevenLabs TTS smoke test

The initial TTS milestone converts a text string into an MP3 file using a configured ElevenLabs voice. It deliberately tests speech generation separately from the live capture/translation loop; audio playback, streaming, speaker diarization, and voice-profile resolution are subsequent tasks.

Add these values to your local `.env` (never commit the file):

```env
ELEVENLABS_API_KEY=your_elevenlabs_api_key
ELEVENLABS_VOICE_ID=your_authorized_voice_id
ELEVENLABS_MODEL=eleven_flash_v2_5
ELEVENLABS_OUTPUT_FORMAT=mp3_44100_128
```

Generate a short test clip:

```bash
python run_tts_test.py --text "Hello. This is a VoxBridge speech synthesis test."
```

The output is saved to `recordings/tts_test.mp3`. Play it with:

```bash
ffplay -autoexit recordings/tts_test.mp3
```

Run the mocked TTS tests (no ElevenLabs API key or credits required):

```bash
python -m unittest discover -s tests -p 'test_elevenlabs_tts.py' -v
```

The initial provider uses the ElevenLabs `POST /v1/text-to-speech/{voice_id}` endpoint and returns encoded audio bytes plus request latency. The default Flash model and output format are configurable. See the [ElevenLabs text-to-speech API reference](https://elevenlabs.io/docs/api-reference/text-to-speech/convert/).

**Important:** This milestone uses one manually configured voice ID. It does not clone the source speaker automatically. Voice cloning/enrollment must use a voice the user owns or is authorized to use. The later speaker-management phase will map recognized speaker IDs to approved voice IDs.


### Phase 5 — Live translated audio playback (Linux prototype)

This phase connects the existing streaming Deepgram ASR and translation providers to Cartesia WebSocket TTS and FFplay raw-PCM playback.

Configure the following values in your local `.env`:

```env
DEEPGRAM_API_KEY=...
TRANSLATION_PROVIDER=groq
GROQ_API_KEY=...
GROQ_MODEL=openai/gpt-oss-120b
TARGET_LANGUAGE=en
CARTESIA_API_KEY=...
CARTESIA_VOICE_ID=...
CARTESIA_MODEL=sonic-3.6
```

Run the live pipeline:

```bash
python run_live_dubbing.py --device-index 0 --duration 120 --language-hint hi
```

The original utterance-based prototype captured Linux desktop loopback audio, streamed it to Deepgram, waited for an utterance-final event, translated the utterance, streamed Cartesia PCM chunks over a persistent WebSocket, and wrote chunks to FFplay. The current phrase-level runner is documented in the implementation update below and in `docs/DEVELOPMENT_STATUS.md`.

Install FFmpeg/FFplay on Linux before running. Use headphones during testing: translated output may otherwise be captured again by the desktop loopback source and create feedback.

**Latency note:** This milestone is not yet sub-second live dubbing. The earlier utterance-based implementation waited for Deepgram's utterance-final event. The newer phrase-level implementation can dispatch finalized sentences earlier when Deepgram emits punctuation in finalized chunks, but it still waits for stable ASR text and a complete translated phrase before TTS begins. Cartesia streams audio chunks, but it cannot remove upstream speech-finalization and translation delays. Predictive lookahead for prerecorded media is a separate mode.

Cartesia's WebSocket API supports real-time audio chunk delivery and text continuations; see the [WebSocket API](https://docs.cartesia.ai/2024-11-13/api-reference/tts/websocket) and [realtime quickstart](https://docs.cartesia.ai/get-started/realtime-text-to-speech-quickstart).

### Cartesia TTS smoke test

The standalone `run_cartesia_tts_test.py` command remains available to save an MP3 for provider validation. The live pipeline above uses raw PCM WebSocket chunks instead of MP3 file generation.

Run mocked Cartesia provider tests:

```bash
python -m unittest discover -s tests -p 'test_cartesia_tts.py' -v
python -m unittest discover -s tests -p 'test_streaming_playback.py' -v
```



---

## Current implementation update — 26 December 2026

The current development branch is `feature/incremental-phrase-dubbing`. For the authoritative implementation ledger, validation checklist, known limitations, and prioritized pending work, see **[`docs/DEVELOPMENT_STATUS.md`](docs/DEVELOPMENT_STATUS.md)**.

### Phrase-level live dubbing (new branch; local validation pending)

The live runner now uses `providers/asr/phrase_assembler.py` to dispatch stable, finalized ASR text at sentence punctuation, a configurable word/character limit, or Deepgram's `speech_final` boundary. Interim hypotheses are not sent to translation or TTS. A bounded FIFO queue and one sequential worker preserve phrase order and prevent overlapping generated speech.

Run:

```bash
python -m unittest discover -s tests -v
python run_live_dubbing.py --device-index 1 --duration 60 --language-hint hi
```

Optional phrase controls:

```bash
python run_live_dubbing.py --device-index 1 --duration 60 \
  --language-hint hi --phrase-max-words 24 --phrase-max-chars 180 --queue-size 8
```

The runner reports approximate phrase-finalization timing, queue wait, translation latency, Cartesia first-chunk latency, first-chunk submission to FFplay, and TTS stream/pipe-write duration. FFplay submission is not an exact measurement of audible onset. Capture-to-finalization and audible playback timing still need more rigorous instrumentation.

**Do not interpret this milestone as sub-second or fully synchronized dubbing.** The phrase assembler reduces avoidable waiting for a complete utterance when punctuation is finalized earlier, but ASR finalization and complete-phrase translation remain in the critical path. Predictive media lookahead, automatic speaker identity mapping, source muting, Windows capture, UI, and production hardening remain pending.

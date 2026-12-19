# VoxBridge — Linux Audio Foundation

This milestone provides Linux desktop-output capture, offline VAD, and an incremental streaming VAD segmenter. It does not yet perform cloud transcription, translation, TTS, or translated playback.

## Implemented

- Enumerate desktop-output monitor sources through SoundCard.
- Capture desktop audio as PCM.
- Detect speech using WebRTC VAD.
- Split arbitrary capture blocks into valid 10/20/30 ms VAD frames.
- Preserve a short pre-roll and configurable trailing silence.
- Emit segments with sample-based start/end positions and sample rate.
- Bound continuous segment length to avoid unbounded memory growth.
- Save live emitted segments as PCM16 WAV files.
- Measure process RAM during live capture.

## Linux setup

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Check the audio server and list monitor sources:

```bash
pactl info
pactl list short sources
python main.py list-devices
```

Choose the monitor source associated with the desktop output that is playing audio, not a physical microphone.

## Run the live streaming VAD test

Start the test, then play speech through the selected desktop output:

```bash
python test_streaming_capture.py --device-index 0 --duration 60
```

Optional capture settings:

```bash
python test_streaming_capture.py --device-index 0 --sample-rate 48000 --channels 2 --block-ms 100 --duration 60
```

The test writes completed segments to recordings/streaming_segments/ while capture is still running. It prints source-timeline timestamps, segment duration, and current RAM. Stop early with Ctrl+C; an active segment is flushed before exit.

Listen to generated clips:

```bash
for file in recordings/streaming_segments/*.wav; do
  ffplay -nodisp -autoexit "$file"
done
```

No API key or cloud service is required.

## Run deterministic unit tests

```bash
python -m unittest discover -s tests -v
```

The tests use a deterministic fake VAD to check framing, timestamps, silence trimming, flush behavior, and invalid frame configuration. They do not require desktop audio.

## Existing offline tests

```bash
python test_vad.py
python main.py record --device-index 0 --duration 30
```

## Current limitations

- Linux monitor capture only; Windows WASAPI support is a later adapter.
- One selected desktop output is captured at a time.
- Original desktop audio is not muted or ducked.
- The maximum segment length is a safety cap; continuous speech beyond it is split into consecutive chunks.
- An incomplete final VAD frame is discarded on shutdown.
- Live capture still needs to be manually validated on the target PipeWire/PulseAudio setup.
- ASR, translation, voice profiles, TTS, playback mixing, and synchronization are not integrated yet.
- Generic loopback capture sees only audio already rendered; it cannot provide future audio for predictive dubbing.

## Next milestone

After the streaming capture and unit tests pass locally, add a streaming ASR provider behind an interface. Keep credentials in a local .env file and never commit them. Translation should follow once transcript streaming is reliable.

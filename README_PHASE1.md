# VoxBridge — Phase 1 Linux Audio Foundation

This milestone implements **desktop-output monitor discovery and WAV capture**.
It does not yet implement VAD, transcription, translation, TTS, or playback.

## 1. What this milestone does

- Enumerates Linux loopback/monitor audio sources through SoundCard.
- Lets you choose a monitor source by its displayed index.
- Captures desktop output as floating-point PCM.
- Writes a standard mono/stereo PCM16 WAV file.
- Reports process RAM while recording.
- Uses a platform-independent `AudioSource` interface so a Windows WASAPI
  implementation can be added later without changing the pipeline.

## 2. Linux audio requirements

SoundCard uses the PulseAudio interface on Linux. On PipeWire systems, the
`pipewire-pulse` compatibility service should normally provide that interface.

Check the server:

```bash
pactl info
```

List sources:

```bash
pactl list short sources
```

A desktop-output monitor source often has a name containing `.monitor` or
`Monitor of ...`. The application enumerates these instead of hardcoding a
source name.

If `pactl` is missing, install the PulseAudio client utilities using your
distribution's package manager. Do not install or replace your audio server
without first checking the current desktop audio setup.

## 3. Create the environment

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 4. Discover monitor sources

```bash
python main.py list-devices
```

Example output (names vary by machine):

```text
Available desktop-audio monitor sources:
[0] Monitor of Built-in Audio Analog Stereo (id=...)
```

Choose the index corresponding to the desktop output you want to capture.
This should be a monitor source, not a physical microphone.

## 5. Record desktop audio

Play audio in a browser or media player, then run:

```bash
python main.py record --device-index 0 --duration 30
```

Specify another output path:

```bash
python main.py record \
  --device-index 0 \
  --duration 60 \
  --output recordings/test_60s.wav
```

The default format is 16 kHz mono PCM16. To test stereo at 48 kHz:

```bash
python main.py record \
  --device-index 0 \
  --duration 30 \
  --sample-rate 48000 \
  --channels 2 \
  --output recordings/stereo_48k.wav
```

Stop early with Ctrl+C.

## 6. Verify the recording

If `ffplay` is installed:

```bash
ffplay recordings/desktop_capture.wav
```

Or inspect its metadata:

```bash
ffprobe recordings/desktop_capture.wav
```

Listen for the actual desktop output. If the WAV contains microphone sound or silence,
you likely selected the wrong source.

## 7. Common problems

### No monitor sources found

Run:

```bash
pactl list short sources
```

Check that a monitor source exists and that `pipewire-pulse` or PulseAudio is running.
Some systems expose monitor devices differently. If your setup does not expose one,
we will add a PipeWire-native capture backend rather than guessing a device.

### Permission or connection errors

Confirm that the current user session can access the audio server:

```bash
pactl info
```

Run the application as your normal desktop user. Avoid running it with `sudo`,
because that can disconnect it from the user's audio session.

### WAV is silent

- Confirm that audio is playing during capture.
- Select the monitor belonging to the active output device.
- Check desktop volume and mute state.
- Try another monitor source from the device list.

### Capture is choppy

First test at 48 kHz with a 100 ms block. We will measure capture stability before
changing block sizes or introducing more complex audio backends.

## 8. Current limitations

- This milestone captures one selected desktop output.
- It does not yet capture microphone input or mix multiple sources.
- It does not mute or duck the original audio.
- It does not yet perform speech detection.
- It does not yet synchronize translated speech.
- Device enumeration and capture behavior depend on the Linux audio backend.

## 9. Next milestone

After confirming a clean recording, the next implementation step is:

1. Add WebRTC VAD.
2. Convert capture blocks into valid 10/20/30 ms VAD frames.
3. Add pre-roll and trailing-silence handling.
4. Emit timestamped speech segments.
5. Save detected speech segments separately for inspection.
6. Run a 10-minute stability and memory test.

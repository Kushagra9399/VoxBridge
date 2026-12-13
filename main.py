import argparse
import sys
import time
import wave
from pathlib import Path

import numpy as np
import psutil

from audio.linux_capture import LinuxMonitorSource, list_loopback_devices
from config import SAMPLE_RATE, CHANNELS, BLOCK_DURATION_MS


def list_devices():
    devices = list_loopback_devices()
    if not devices:
        print("No loopback/monitor sources were found.")
        print("On PipeWire, verify that pipewire-pulse is running; then run: pactl list short sources")
        return 1

    print("Available desktop-audio monitor sources:")
    for index, device in enumerate(devices):
        print(f"[{index}] {device['name']}  (id={device['id']})")
    print("\nUse the index with: python main.py record --device-index 0")
    return 0


def record_audio(args):
    devices = list_loopback_devices()
    if not devices:
        print("No loopback sources found. Run: python main.py list-devices")
        return 1

    if args.device_index < 0 or args.device_index >= len(devices):
        print(f"Invalid device index. Choose a number from 0 to {len(devices)-1}.")
        return 1

    device = devices[args.device_index]
    output = Path(args.output).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)

    source = LinuxMonitorSource(
        device_id=device["id"],
        sample_rate=args.sample_rate,
        channels=args.channels,
        block_duration_ms=args.block_ms,
    )

    process = psutil.Process()
    peak_rss = process.memory_info().rss
    frames_written = 0
    started = time.monotonic()

    print(f"Capturing: {device['name']}")
    print(f"Output: {output.resolve()}")
    print(f"Format: {args.sample_rate} Hz, {args.channels} channel(s), PCM16 WAV")
    print("Press Ctrl+C to stop early.")

    try:
        source.start()
        with wave.open(str(output), "wb") as wav_file:
            wav_file.setnchannels(args.channels)
            wav_file.setsampwidth(2)
            wav_file.setframerate(args.sample_rate)

            while time.monotonic() - started < args.duration:
                audio = source.read()
                if audio is None or audio.size == 0:
                    continue

                # SoundCard returns floating-point audio, normally in [-1, 1].
                audio = np.asarray(audio, dtype=np.float32)
                audio = np.clip(audio, -1.0, 1.0)
                pcm16 = (audio * 32767.0).astype("<i2")
                wav_file.writeframes(pcm16.tobytes())

                frames_written += len(audio)
                peak_rss = max(peak_rss, process.memory_info().rss)

                elapsed = time.monotonic() - started
                if int(elapsed) != int(elapsed - args.block_ms / 1000):
                    current_mb = process.memory_info().rss / (1024 * 1024)
                    print(
                        f"\rCaptured {elapsed:5.1f}s | "
                        f"RAM {current_mb:6.1f} MB",
                        end="",
                        flush=True,
                    )

    except KeyboardInterrupt:
        print("\nCapture stopped by user.")
    except Exception as exc:
        print(f"\nCapture failed: {exc}", file=sys.stderr)
        print("Check that the selected monitor source exists and is not muted.")
        return 1
    finally:
        source.stop()

    elapsed = max(time.monotonic() - started, 0.001)
    peak_mb = peak_rss / (1024 * 1024)
    actual_seconds = frames_written / args.sample_rate

    print("\n\nCapture complete.")
    print(f"Recorded audio: {actual_seconds:.2f} seconds")
    print(f"Wall-clock time: {elapsed:.2f} seconds")
    print(f"Peak process RSS: {peak_mb:.1f} MB")
    print(f"Saved WAV: {output.resolve()}")
    print("Listen to the WAV and confirm that it contains desktop output, not microphone input.")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="VoxBridge Phase 1: Linux desktop audio capture"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list-devices", help="List desktop audio monitor sources")

    record = subparsers.add_parser("record", help="Record desktop audio to a WAV file")
    record.add_argument("--device-index", type=int, default=0)
    record.add_argument("--duration", type=float, default=30.0)
    record.add_argument("--output", default="recordings/desktop_capture.wav")
    record.add_argument("--sample-rate", type=int, default=SAMPLE_RATE)
    record.add_argument("--channels", type=int, default=CHANNELS)
    record.add_argument("--block-ms", type=int, default=BLOCK_DURATION_MS)
    return parser


if __name__ == "__main__":
    args = build_parser().parse_args()
    if args.command == "list-devices":
        raise SystemExit(list_devices())
    if args.command == "record":
        raise SystemExit(record_audio(args))

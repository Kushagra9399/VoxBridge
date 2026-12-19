"""Capture desktop loopback audio and emit speech segments in real time.

Run:
    python test_streaming_capture.py --device-index 0 --duration 60

Play speech through the selected desktop output while this script is running.
This is a manual integration test; it does not call any cloud API.
"""

import argparse
import signal
import sys
import time
import wave
from pathlib import Path

import numpy as np
import psutil

from audio.linux_capture import LinuxMonitorSource, list_loopback_devices
from audio.streaming_segmenter import StreamingVADSegmenter


def write_segment(segment, output_dir: Path, number: int) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"speech_{number:04d}.wav"
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(segment.sample_rate)
        wav_file.writeframes(segment.audio.astype("<i2", copy=False).tobytes())
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="VoxBridge live streaming VAD capture test")
    parser.add_argument("--device-index", type=int, default=0)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--sample-rate", type=int, default=48000)
    parser.add_argument("--channels", type=int, default=2)
    parser.add_argument("--block-ms", type=int, default=100)
    parser.add_argument("--output-dir", default="recordings/streaming_segments")
    args = parser.parse_args()

    if args.duration <= 0:
        parser.error("--duration must be positive")

    devices = list_loopback_devices()
    if not devices:
        print("No desktop monitor sources found. Run: python main.py list-devices")
        return 1
    if not 0 <= args.device_index < len(devices):
        print(f"Invalid device index. Choose 0..{len(devices) - 1}")
        return 1

    device = devices[args.device_index]
    source = LinuxMonitorSource(
        device_id=device["id"],
        sample_rate=args.sample_rate,
        channels=args.channels,
        block_duration_ms=args.block_ms,
    )
    segmenter = StreamingVADSegmenter(sample_rate=args.sample_rate)
    output_dir = Path(args.output_dir).expanduser()
    process = psutil.Process()
    peak_rss = process.memory_info().rss
    segment_count = 0
    stop_requested = False

    def request_stop(_signum, _frame):
        nonlocal stop_requested
        stop_requested = True

    previous_handler = signal.signal(signal.SIGINT, request_stop)
    started = time.monotonic()
    print(f"Capturing desktop output: {device['name']}")
    print(f"Duration: {args.duration:.1f}s | VAD: {args.sample_rate} Hz / 30 ms")
    print("Speak/play dialogue through the desktop. Press Ctrl+C to stop early.")

    try:
        source.start()
        while not stop_requested and time.monotonic() - started < args.duration:
            audio = source.read()
            for segment in segmenter.process(audio):
                segment_count += 1
                path = write_segment(segment, output_dir, segment_count)
                print(
                    f"Segment {segment_count:04d}: "
                    f"{segment.start_sample / args.sample_rate:.2f}s - "
                    f"{segment.end_sample / args.sample_rate:.2f}s "
                    f"({segment.duration_ms:.0f} ms) -> {path}"
                )

            peak_rss = max(peak_rss, process.memory_info().rss)
            elapsed = time.monotonic() - started
            print(
                f"\rListening {elapsed:5.1f}s | segments {segment_count} | "
                f"RAM {process.memory_info().rss / 1048576:.1f} MB",
                end="",
                flush=True,
            )

        final_segment = segmenter.flush()
        if final_segment is not None:
            segment_count += 1
            path = write_segment(final_segment, output_dir, segment_count)
            print(f"\nFinal segment: {path} ({final_segment.duration_ms:.0f} ms)")

    except Exception as exc:
        print(f"\nCapture failed: {exc}", file=sys.stderr)
        return 1
    finally:
        source.stop()
        signal.signal(signal.SIGINT, previous_handler)

    print("\n\nStreaming capture test complete.")
    print(f"Segments written: {segment_count}")
    print(f"Peak process RSS: {peak_rss / 1048576:.1f} MB")
    print(f"Output directory: {output_dir.resolve()}")
    if segment_count == 0:
        print("No speech segments detected. Confirm desktop audio is playing and try again.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

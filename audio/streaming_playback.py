"""Incremental raw-PCM playback through FFplay on Linux."""
from __future__ import annotations

import asyncio


class FFplayStreamPlayer:
    def __init__(self, sample_rate: int = 24000, channels: int = 1):
        self.sample_rate = sample_rate
        self.channels = channels
        self.process = None

    async def start(self) -> None:
        if self.process is not None:
            return
        self.process = await asyncio.create_subprocess_exec(
            "ffplay", "-f", "s16le", "-ar", str(self.sample_rate),
            "-ac", str(self.channels), "-probesize", "32",
            "-analyzeduration", "0", "-nodisp", "-loglevel", "error", "-",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )

    async def write(self, pcm_chunk: bytes) -> None:
        if not pcm_chunk:
            return
        if self.process is None:
            await self.start()
        if self.process.returncode is not None or self.process.stdin is None:
            raise RuntimeError("FFplay exited before audio playback completed")
        self.process.stdin.write(pcm_chunk)
        await self.process.stdin.drain()

    async def close(self) -> None:
        process, self.process = self.process, None
        if process is None:
            return
        if process.stdin and not process.stdin.is_closing():
            process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), timeout=5)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()

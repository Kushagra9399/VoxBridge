"""Tests for the FFplay streaming player without launching a real process."""
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from audio.streaming_playback import FFplayStreamPlayer


class StreamingPlaybackTests(unittest.IsolatedAsyncioTestCase):
    async def test_write_starts_player_and_writes_bytes(self):
        process = MagicMock()
        process.returncode = None
        process.stdin = MagicMock()
        process.stdin.is_closing.return_value = False
        process.stdin.write = MagicMock()
        process.stdin.drain = AsyncMock()
        with patch("asyncio.create_subprocess_exec", new=AsyncMock(return_value=process)):
            player = FFplayStreamPlayer(24000)
            await player.write(b"pcm")
            process.stdin.write.assert_called_once_with(b"pcm")
            process.stdin.drain.assert_awaited_once()
            player.process = None

    async def test_empty_chunk_is_ignored(self):
        player = FFplayStreamPlayer()
        await player.write(b"")
        self.assertIsNone(player.process)


if __name__ == "__main__":
    unittest.main()

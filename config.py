"""Central configuration for the VoxBridge prototype."""

SAMPLE_RATE = 16000
CHANNELS = 1
BLOCK_DURATION_MS = 100

# These are deliberately conservative defaults for the first capture test.
# VAD will later use 10, 20, or 30 ms frames independently of capture blocks.

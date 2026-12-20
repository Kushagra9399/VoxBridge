

### Phase 4 — Cartesia TTS smoke test

The current TTS test provider is Cartesia Sonic. The integration uses the Cartesia `POST /tts/bytes` endpoint and writes the returned MP3 bytes to disk. It is intentionally a standalone provider smoke test; it is not yet connected to the live ASR/translation runner or desktop playback.

Add the following to your local `.env` (never commit API keys):

```env
CARTESIA_API_KEY=your_cartesia_api_key
CARTESIA_VOICE_ID=your_cartesia_voice_id
CARTESIA_MODEL=sonic-3.6
CARTESIA_LANGUAGE=en
CARTESIA_SAMPLE_RATE=44100
CARTESIA_BIT_RATE=128000
```

Get an API key from [Cartesia API keys](https://play.cartesia.ai/keys). Choose a voice in the Cartesia playground/voice library and copy its voice ID. Use a voice available to your account.

Run the mocked provider tests (no API key or credits consumed):

```bash
python -m unittest discover -s tests -p 'test_cartesia_tts.py' -v
```

Generate a test clip:

```bash
python run_cartesia_tts_test.py --text "Hello. This is a VoxBridge speech synthesis test."
ffplay -autoexit recordings/cartesia_tts_test.mp3
```

You can override the language with `--language`, for example `--language hi`. Cartesia voice and model language support must match the selected voice/model.

The provider returns the same `GeneratedSpeech` result shape used by the TTS layer: encoded audio, content type, voice ID, model ID and generation latency. Cartesia is the active smoke-test path on this branch; the existing ElevenLabs implementation is retained as an optional provider. This does not yet perform speaker diarization, speaker-to-voice mapping, cloning, streaming playback, audio mixing or synchronization.

See the [Cartesia TTS API documentation](https://docs.cartesia.ai/).

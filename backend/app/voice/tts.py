"""Text-to-speech via ElevenLabs, streamed as audio chunks so playback can
start before the whole clip is synthesized. Sentence-level chunking (done by
the caller, e.g. voice/ws_handler.py) lets TTS start on the first sentence of
a reply while Claude is still streaming the rest of the text."""
from collections.abc import AsyncIterator

import httpx

from app.core.config import settings

_TTS_URL = (
    "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"
    "?output_format=mp3_44100_128"
)


async def synthesize_speech_stream(text: str) -> AsyncIterator[bytes]:
    if not text.strip():
        return
    url = _TTS_URL.format(voice_id=settings.elevenlabs_voice_id)
    headers = {
        "xi-api-key": settings.elevenlabs_api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload = {
        "text": text,
        "model_id": "eleven_turbo_v2_5",
        "voice_settings": {"stability": 0.4, "similarity_boost": 0.75},
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        async with client.stream("POST", url, headers=headers, json=payload) as response:
            response.raise_for_status()
            async for chunk in response.aiter_bytes():
                if chunk:
                    yield chunk

"""Speech-to-text via OpenAI Whisper."""
import io
from functools import lru_cache

from openai import AsyncOpenAI

from app.core.config import settings


@lru_cache
def _get_client() -> AsyncOpenAI:
    return AsyncOpenAI(api_key=settings.openai_api_key)


async def transcribe_audio(audio_bytes: bytes, filename: str = "audio.webm") -> str:
    buffer = io.BytesIO(audio_bytes)
    buffer.name = filename
    transcript = await _get_client().audio.transcriptions.create(
        model=settings.openai_stt_model,
        file=buffer,
    )
    return transcript.text.strip()

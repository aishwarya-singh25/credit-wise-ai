"""Small audio/text framing helpers used by the voice WebSocket handler."""
import re
import struct

from app.voice.vad import SAMPLE_RATE

_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    """Wraps raw 16-bit mono PCM in a minimal WAV header so it can be handed
    to the Whisper API, which expects a container format rather than raw
    samples."""
    num_channels = 1
    bits_per_sample = 16
    byte_rate = sample_rate * num_channels * bits_per_sample // 8
    block_align = num_channels * bits_per_sample // 8
    data_size = len(pcm_bytes)

    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,  # PCM format
        num_channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        data_size,
    )
    return header + pcm_bytes


def pop_complete_sentences(buffer: str) -> tuple[list[str], str]:
    """Splits `buffer` into complete sentences plus a trailing remainder that
    isn't sentence-terminated yet. Used to start TTS synthesis on each
    sentence as soon as it's fully streamed, instead of waiting for the whole
    reply."""
    parts = _SENTENCE_BOUNDARY.split(buffer)
    if len(parts) <= 1:
        return [], buffer
    *complete, remainder = parts
    return [p for p in complete if p.strip()], remainder

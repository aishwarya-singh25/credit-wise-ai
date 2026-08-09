"""WebSocket voice pipeline: the client streams raw 16kHz mono PCM16 audio
frames; we run VAD to detect end-of-utterance, transcribe with Whisper, run
the utterance through the same conversation orchestrator used by text chat,
and stream the reply back as both text tokens and sentence-chunked TTS audio
for low perceived latency.

Wire protocol (kept intentionally simple):
  client -> server: binary frames = raw PCM16 audio; text frame {"type":"end"} to close
  server -> client: JSON text frames {"type": "transcript"|"token"|"guardrail"|"done", ...}
                     binary frames = MP3 audio chunks for the current sentence
"""
from uuid import UUID

from fastapi import WebSocket, WebSocketDisconnect

from app.agent.orchestrator import handle_user_turn
from app.db.models import Conversation
from app.db.session import AsyncSessionLocal
from app.voice.audio_utils import pcm16_to_wav, pop_complete_sentences
from app.voice.stt import transcribe_audio
from app.voice.tts import synthesize_speech_stream
from app.voice.vad import FRAME_BYTES, UtteranceDetector


async def _handle_utterance(websocket: WebSocket, conversation_id: UUID, pcm_bytes: bytes) -> bool:
    """Transcribes + runs one full turn. Returns False if the conversation ended."""
    transcript = await transcribe_audio(pcm16_to_wav(pcm_bytes), filename="utterance.wav")
    if not transcript:
        return True
    await websocket.send_json({"type": "transcript", "text": transcript})

    async with AsyncSessionLocal() as db:
        conversation = await db.get(Conversation, conversation_id)
        if conversation is None:
            await websocket.send_json({"type": "error", "message": "conversation not found"})
            return False

        sentence_buffer = ""
        still_active = True
        async for event in handle_user_turn(db, conversation, transcript):
            if event.type == "token":
                await websocket.send_json({"type": "token", "text": event.data["text"]})
                sentence_buffer += event.data["text"]
                sentences, sentence_buffer = pop_complete_sentences(sentence_buffer)
                for sentence in sentences:
                    async for audio_chunk in synthesize_speech_stream(sentence):
                        await websocket.send_bytes(audio_chunk)
            elif event.type == "guardrail":
                await websocket.send_json({"type": "guardrail", **event.data})
            elif event.type == "done":
                if sentence_buffer.strip():
                    async for audio_chunk in synthesize_speech_stream(sentence_buffer):
                        await websocket.send_bytes(audio_chunk)
                await websocket.send_json({"type": "done", **event.data})
                still_active = event.data.get("status") == "active"
        return still_active


async def handle_voice_websocket(websocket: WebSocket, conversation_id: UUID) -> None:
    await websocket.accept()
    detector = UtteranceDetector()
    frame_buffer = bytearray()
    utterance_buffer = bytearray()

    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break

            if "bytes" in message and message["bytes"] is not None:
                frame_buffer += message["bytes"]
                # Feed complete VAD frames as they accumulate; keep the remainder for next recv.
                while len(frame_buffer) >= FRAME_BYTES:
                    frame = bytes(frame_buffer[:FRAME_BYTES])
                    del frame_buffer[:FRAME_BYTES]
                    utterance_buffer += frame
                    if detector.feed(frame):
                        active = await _handle_utterance(
                            websocket, conversation_id, bytes(utterance_buffer)
                        )
                        utterance_buffer = bytearray()
                        detector.reset()
                        if not active:
                            await websocket.close()
                            return
            elif "text" in message and message["text"] is not None:
                import json

                try:
                    payload = json.loads(message["text"])
                except json.JSONDecodeError:
                    continue
                if payload.get("type") == "end":
                    break
    except WebSocketDisconnect:
        pass

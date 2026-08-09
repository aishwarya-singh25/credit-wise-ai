import uuid

from fastapi import APIRouter, WebSocket

from app.voice.ws_handler import handle_voice_websocket

router = APIRouter(tags=["voice"])


@router.websocket("/api/chat/{conversation_id}/voice")
async def voice_ws(websocket: WebSocket, conversation_id: uuid.UUID):
    await handle_voice_websocket(websocket, conversation_id)

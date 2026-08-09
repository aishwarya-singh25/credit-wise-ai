"""Lightweight voice-activity detection used to detect end-of-utterance while
the client streams raw PCM audio over the WebSocket, so we can kick off
transcription the moment the user stops talking instead of waiting for an
explicit "stop recording" click (this is what makes the voice pipeline feel
like a real-time conversation rather than record-and-send).
"""
import webrtcvad

SAMPLE_RATE = 16000
FRAME_MS = 30
FRAME_BYTES = int(SAMPLE_RATE * (FRAME_MS / 1000.0)) * 2  # 16-bit mono PCM


class UtteranceDetector:
    """Feed it 30ms 16kHz mono PCM frames; it tells you when it thinks the
    user has finished speaking (`silence_ms` of continuous non-speech after
    having heard some speech)."""

    def __init__(self, silence_ms: int = 700, aggressiveness: int = 2):
        self._vad = webrtcvad.Vad(aggressiveness)
        self._silence_frames_needed = silence_ms // FRAME_MS
        self._consecutive_silence = 0
        self._heard_speech = False

    def feed(self, frame: bytes) -> bool:
        """Returns True when end-of-utterance is detected."""
        if len(frame) != FRAME_BYTES:
            return False
        is_speech = self._vad.is_speech(frame, SAMPLE_RATE)
        if is_speech:
            self._heard_speech = True
            self._consecutive_silence = 0
            return False
        if self._heard_speech:
            self._consecutive_silence += 1
            if self._consecutive_silence >= self._silence_frames_needed:
                return True
        return False

    def reset(self) -> None:
        self._consecutive_silence = 0
        self._heard_speech = False

import { useCallback, useEffect, useRef, useState } from "react";
import { useAudioPlayer } from "./useAudioPlayer";

// Captures the mic, downsamples to 16kHz mono PCM16 (matching the backend's
// VAD frame format), streams it over a WebSocket, and plays back TTS audio
// chunks as they arrive. This is the streaming counterpart to
// useChatStream — same conversation/turn semantics, voice in and out.

export type VoiceStatus = "idle" | "connecting" | "listening" | "speaking" | "error" | "ended";

interface TranscriptEntry {
  role: "user" | "assistant";
  text: string;
}

const TARGET_SAMPLE_RATE = 16000;

export function useVoiceChat(conversationId: string | null) {
  const [status, setStatus] = useState<VoiceStatus>("idle");
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [error, setError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const { enqueue } = useAudioPlayer();
  const assistantBufferRef = useRef("");

  const stop = useCallback(() => {
    wsRef.current?.send(JSON.stringify({ type: "end" }));
    wsRef.current?.close();
    wsRef.current = null;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    audioCtxRef.current?.close();
    audioCtxRef.current = null;
    setStatus("idle");
  }, []);

  const start = useCallback(async () => {
    if (!conversationId) return;
    setError(null);
    setStatus("connecting");

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const protocol = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${protocol}://${window.location.host}/api/chat/${conversationId}/voice`);
      ws.binaryType = "arraybuffer";
      wsRef.current = ws;

      ws.onopen = () => setStatus("listening");
      ws.onerror = () => setError("Voice connection error.");
      ws.onclose = () => setStatus((s) => (s === "error" ? s : "idle"));

      ws.onmessage = (event) => {
        if (typeof event.data === "string") {
          const msg = JSON.parse(event.data);
          if (msg.type === "transcript") {
            setTranscript((prev) => [...prev, { role: "user", text: msg.text }]);
            assistantBufferRef.current = "";
          } else if (msg.type === "token") {
            assistantBufferRef.current += msg.text;
            setTranscript((prev) => {
              const withoutPartial = prev.filter((_, i) => i !== prev.length - 1 || prev[i].role !== "assistant");
              return [...withoutPartial, { role: "assistant", text: assistantBufferRef.current }];
            });
            setStatus("speaking");
          } else if (msg.type === "done") {
            if (msg.status !== "active") setStatus("ended");
            else setStatus("listening");
          } else if (msg.type === "error") {
            setError(msg.message);
          }
        } else {
          enqueue(new Blob([event.data], { type: "audio/mpeg" }));
        }
      };

      // Capture mic audio, downsample to 16kHz mono PCM16, stream as binary frames.
      const audioCtx = new AudioContext();
      audioCtxRef.current = audioCtx;
      const source = audioCtx.createMediaStreamSource(stream);
      const processor = audioCtx.createScriptProcessor(4096, 1, 1);
      const ratio = audioCtx.sampleRate / TARGET_SAMPLE_RATE;

      processor.onaudioprocess = (e) => {
        if (ws.readyState !== WebSocket.OPEN) return;
        const input = e.inputBuffer.getChannelData(0);
        const outLength = Math.floor(input.length / ratio);
        const pcm16 = new Int16Array(outLength);
        for (let i = 0; i < outLength; i++) {
          const sample = input[Math.floor(i * ratio)];
          pcm16[i] = Math.max(-1, Math.min(1, sample)) * 0x7fff;
        }
        ws.send(pcm16.buffer);
      };

      source.connect(processor);
      processor.connect(audioCtx.destination);
    } catch (err) {
      setStatus("error");
      setError((err as Error).message || "Could not access microphone.");
    }
  }, [conversationId, enqueue]);

  useEffect(() => () => stop(), [stop]);

  return { status, transcript, error, start, stop };
}

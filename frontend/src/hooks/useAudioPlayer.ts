import { useCallback, useRef } from "react";

// Queues MP3 blobs and plays them back to back, so sentence-chunked TTS
// audio arriving over the WebSocket plays as one continuous stream instead
// of overlapping or cutting each other off.
export function useAudioPlayer() {
  const queueRef = useRef<Blob[]>([]);
  const playingRef = useRef(false);
  const audioElRef = useRef<HTMLAudioElement | null>(null);

  const playNext = useCallback(() => {
    const next = queueRef.current.shift();
    if (!next) {
      playingRef.current = false;
      return;
    }
    playingRef.current = true;
    const url = URL.createObjectURL(next);
    const audio = audioElRef.current ?? new Audio();
    audioElRef.current = audio;
    audio.src = url;
    audio.onended = () => {
      URL.revokeObjectURL(url);
      playNext();
    };
    audio.play().catch(() => playNext());
  }, []);

  const enqueue = useCallback(
    (blob: Blob) => {
      queueRef.current.push(blob);
      if (!playingRef.current) playNext();
    },
    [playNext]
  );

  return { enqueue };
}

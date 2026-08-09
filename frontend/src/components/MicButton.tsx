import type { VoiceStatus } from "../hooks/useVoiceChat";

const LABELS: Record<VoiceStatus, string> = {
  idle: "Start voice",
  connecting: "Connecting…",
  listening: "Listening… tap to stop",
  speaking: "Speaking…",
  error: "Try again",
  ended: "Conversation ended",
};

export default function MicButton({
  status,
  onToggle,
}: {
  status: VoiceStatus;
  onToggle: () => void;
}) {
  const active = status === "listening" || status === "speaking" || status === "connecting";
  return (
    <button
      type="button"
      className={`mic-button ${active ? "mic-button--active" : ""}`}
      onClick={onToggle}
      disabled={status === "ended"}
      aria-label={LABELS[status]}
      title={LABELS[status]}
    >
      <span className="mic-icon" aria-hidden>
        🎙
      </span>
      <span className="mic-label">{LABELS[status]}</span>
    </button>
  );
}

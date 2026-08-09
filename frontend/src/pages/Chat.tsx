import { FormEvent, useEffect, useRef, useState } from "react";
import { api, CreateSessionResponse } from "../api/client";
import MessageBubble from "../components/MessageBubble";
import MicButton from "../components/MicButton";
import { useChatStream } from "../hooks/useChatStream";
import { useVoiceChat } from "../hooks/useVoiceChat";

type Mode = "text" | "voice";

export default function Chat() {
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [maxExchanges, setMaxExchanges] = useState(20);
  const [mode, setMode] = useState<Mode>("text");
  const [input, setInput] = useState("");
  const [initError, setInitError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const { messages, sendMessage, isStreaming, conversationStatus, turnCount, error } =
    useChatStream(conversationId);
  const voice = useVoiceChat(conversationId);

  useEffect(() => {
    api
      .post<CreateSessionResponse>("/chat/session")
      .then((res) => {
        setConversationId(res.conversation_id);
        setMaxExchanges(res.max_exchanges);
      })
      .catch(() => setInitError("Couldn't start a session. Please refresh and try again."));
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, voice.transcript]);

  const ended = conversationStatus !== "active" || voice.status === "ended";

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || ended) return;
    sendMessage(trimmed);
    setInput("");
  }

  return (
    <div className="page page--chat">
      <header className="chat-header">
        <div>
          <h1>CreditWise AI</h1>
          <p className="subtitle">Tell me how you spend, and I'll help you find the right card.</p>
        </div>
        <div className="mode-toggle" role="tablist" aria-label="Input mode">
          <button
            className={mode === "text" ? "mode-toggle__btn mode-toggle__btn--active" : "mode-toggle__btn"}
            onClick={() => setMode("text")}
          >
            Text
          </button>
          <button
            className={mode === "voice" ? "mode-toggle__btn mode-toggle__btn--active" : "mode-toggle__btn"}
            onClick={() => setMode("voice")}
          >
            Voice
          </button>
        </div>
      </header>

      <div className="turn-counter">
        {turnCount}/{maxExchanges} exchanges
      </div>

      {initError && <div className="banner banner--error">{initError}</div>}
      {error && <div className="banner banner--error">{error}</div>}
      {voice.error && <div className="banner banner--error">{voice.error}</div>}
      {ended && <div className="banner banner--info">This conversation has ended. Refresh to start a new one.</div>}

      <div className="chat-window">
        {mode === "text"
          ? messages.map((m) => <MessageBubble key={m.id} message={m} />)
          : voice.transcript.map((t, i) => (
              <MessageBubble
                key={i}
                message={{ id: String(i), role: t.role, content: t.text }}
              />
            ))}
        <div ref={bottomRef} />
      </div>

      {mode === "text" ? (
        <form className="chat-input-row" onSubmit={handleSubmit}>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about rewards, fees, travel perks…"
            disabled={!conversationId || isStreaming || ended}
          />
          <button type="submit" disabled={!conversationId || isStreaming || ended || !input.trim()}>
            Send
          </button>
        </form>
      ) : (
        <div className="voice-controls">
          <MicButton
            status={voice.status}
            onToggle={() => (voice.status === "listening" || voice.status === "speaking" ? voice.stop() : voice.start())}
          />
        </div>
      )}
    </div>
  );
}

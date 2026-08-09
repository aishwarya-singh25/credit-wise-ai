import type { ChatMessage } from "../hooks/useChatStream";

// Strips the [chunk:uuid] citation markers the model emits inline — they're
// used to build the citations panel, not meant to be read by the user.
function stripCitationMarkers(text: string): string {
  return text.replace(/\[chunk:[a-f0-9-]+\]/gi, "").trim();
}

export default function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";
  return (
    <div className={`msg-row ${isUser ? "msg-row--user" : "msg-row--assistant"}`}>
      <div className={`msg-bubble ${isUser ? "msg-bubble--user" : "msg-bubble--assistant"}`}>
        <p>{stripCitationMarkers(message.content) || (isUser ? "" : "…")}</p>
        {message.guardrailFlag && (
          <span className="msg-flag" title="This reply was flagged for review">
            ⚠ flagged
          </span>
        )}
        {message.citations && message.citations.length > 0 && (
          <div className="msg-citations">
            {[...new Set(message.citations.map((c) => c.card_name))].map((name) => (
              <span key={name} className="citation-chip">
                {name}
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

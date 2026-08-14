import { useCallback, useRef, useState } from "react";
import type { Citation } from "../api/client";
import { API_BASE } from "../api/config";

// The chat endpoint streams Server-Sent Events over a POST request, so we
// can't use the browser EventSource API (GET-only) — instead we read the
// fetch response body as a stream and parse the "event: ...\ndata: ...\n\n"
// framing ourselves.

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  guardrailFlag?: boolean;
}

interface DoneEventData {
  message_id?: string;
  status: string;
  turn_count?: number;
  citations?: Citation[];
}

export function useChatStream(conversationId: string | null) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [conversationStatus, setConversationStatus] = useState("active");
  const [turnCount, setTurnCount] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const sendMessage = useCallback(
    async (content: string) => {
      if (!conversationId || isStreaming) return;
      setError(null);

      const userMsg: ChatMessage = { id: crypto.randomUUID(), role: "user", content };
      const assistantId = crypto.randomUUID();
      setMessages((prev) => [...prev, userMsg, { id: assistantId, role: "assistant", content: "" }]);
      setIsStreaming(true);

      const controller = new AbortController();
      abortRef.current = controller;

      try {
        const res = await fetch(`${API_BASE}/chat/${conversationId}/message`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ content }),
          signal: controller.signal,
        });
        if (!res.ok || !res.body) throw new Error(`Request failed: ${res.status}`);

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          // Normalize line endings before splitting: the SSE spec permits
          // \r\n, \r, or \n as line terminators, and this server (sse-starlette
          // over uvicorn) sends \r\n — splitting on a literal "\n\n" never
          // matched, so the whole reply just piled up in `buffer` forever and
          // got silently dropped when the stream closed.
          buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");

          const events = buffer.split("\n\n");
          buffer = events.pop() ?? "";

          for (const raw of events) {
            const eventType = raw.match(/^event:\s*(.*)$/m)?.[1]?.trim() ?? "message";
            const dataLine = raw.match(/^data:\s*(.*)$/m)?.[1] ?? "{}";
            const data = JSON.parse(dataLine);

            if (eventType === "token") {
              setMessages((prev) =>
                prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + data.text } : m))
              );
            } else if (eventType === "guardrail") {
              setMessages((prev) =>
                prev.map((m) => (m.id === assistantId ? { ...m, guardrailFlag: true } : m))
              );
            } else if (eventType === "done") {
              const done = data as DoneEventData;
              setConversationStatus(done.status);
              if (done.turn_count !== undefined) setTurnCount(done.turn_count);
              if (done.citations) {
                setMessages((prev) =>
                  prev.map((m) => (m.id === assistantId ? { ...m, citations: done.citations } : m))
                );
              }
            }
          }
        }
      } catch (err) {
        if ((err as Error).name !== "AbortError") {
          setError((err as Error).message || "Something went wrong. Please try again.");
        }
      } finally {
        setIsStreaming(false);
        abortRef.current = null;
      }
    },
    [conversationId, isStreaming]
  );

  return { messages, sendMessage, isStreaming, conversationStatus, turnCount, error };
}

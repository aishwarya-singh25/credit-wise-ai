import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ConversationDetailResponse, JudgeEvaluationOut } from "../api/client";
import CitationPanel from "../components/CitationPanel";
import JudgeScoreCard from "../components/JudgeScoreCard";

export default function ConversationDetail() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<ConversationDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rejudging, setRejudging] = useState(false);

  const load = useCallback(() => {
    if (!id) return;
    api
      .get<ConversationDetailResponse>(`/admin/conversations/${id}`)
      .then(setData)
      .catch(() => setError("Could not load this conversation."));
  }, [id]);

  useEffect(load, [load]);

  async function handleRejudge() {
    if (!id) return;
    setRejudging(true);
    try {
      const evaluation = await api.post<JudgeEvaluationOut>(`/admin/conversations/${id}/rejudge`);
      setData((prev) => (prev ? { ...prev, judge_evaluation: evaluation } : prev));
    } catch {
      setError("Re-scoring failed.");
    } finally {
      setRejudging(false);
    }
  }

  if (error) return <div className="page banner banner--error">{error}</div>;
  if (!data) return <div className="page">Loading…</div>;

  const { conversation, guardrail_events, judge_evaluation } = data;

  return (
    <div className="page page--admin">
      <Link to="/admin" className="back-link">
        ← Back to dashboard
      </Link>
      <header className="admin-header">
        <div>
          <h1>Conversation detail</h1>
          <p className="subtitle">
            {conversation.channel} · started {new Date(conversation.started_at).toLocaleString()} ·{" "}
            {conversation.turn_count} turns · status: {conversation.status.replace(/_/g, " ")}
          </p>
        </div>
      </header>

      <div className="detail-grid">
        <section className="transcript-panel">
          <h2>Transcript</h2>
          {conversation.messages.map((m) => (
            <div key={m.id} className={`transcript-msg transcript-msg--${m.role}`}>
              <div className="transcript-msg__header">
                <span className="transcript-msg__role">{m.role}</span>
                <span className="transcript-msg__time">{new Date(m.created_at).toLocaleTimeString()}</span>
                {m.input_guardrail_flag && <span className="badge badge--warning">input flagged</span>}
                {m.output_guardrail_flag && <span className="badge badge--warning">output flagged</span>}
              </div>
              <p>{m.content}</p>
              <CitationPanel citations={m.citations} />
            </div>
          ))}
        </section>

        <aside className="side-panel">
          <JudgeScoreCard evaluation={judge_evaluation} onRejudge={handleRejudge} rejudging={rejudging} />

          <div className="guardrail-events">
            <h2>Guardrail events ({guardrail_events.length})</h2>
            {guardrail_events.length === 0 ? (
              <p className="empty-state">No guardrail events triggered.</p>
            ) : (
              <ul>
                {guardrail_events.map((e) => (
                  <li key={e.id} className={`guardrail-event guardrail-event--${e.severity}`}>
                    <strong>{e.type.replace(/_/g, " ")}</strong> ({e.severity})
                    <p>{e.detail}</p>
                    <span className="guardrail-event__time">{new Date(e.created_at).toLocaleString()}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}

import { Link } from "react-router-dom";
import type { ConversationListItem } from "../api/client";

function statusClass(status: string): string {
  if (status === "active") return "badge badge--active";
  if (status.startsWith("terminated")) return "badge badge--warning";
  return "badge badge--neutral";
}

export default function ConversationsTable({ conversations }: { conversations: ConversationListItem[] }) {
  return (
    <div className="table-scroll">
      <table className="conversations-table">
        <thead>
          <tr>
            <th>Started</th>
            <th>Channel</th>
            <th>Status</th>
            <th>Turns</th>
            <th>Guardrail events</th>
            <th>Judge score</th>
          </tr>
        </thead>
        <tbody>
          {conversations.map((c) => (
            <tr key={c.id}>
              <td>
                <Link to={`/admin/conversations/${c.id}`}>{new Date(c.started_at).toLocaleString()}</Link>
              </td>
              <td>{c.channel}</td>
              <td>
                <span className={statusClass(c.status)}>{c.status.replace(/_/g, " ")}</span>
              </td>
              <td>{c.turn_count}</td>
              <td>{c.guardrail_event_count > 0 ? `⚠ ${c.guardrail_event_count}` : "—"}</td>
              <td>{c.overall_judge_score != null ? c.overall_judge_score.toFixed(1) : "—"}</td>
            </tr>
          ))}
          {conversations.length === 0 && (
            <tr>
              <td colSpan={6} className="empty-cell">
                No conversations yet.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

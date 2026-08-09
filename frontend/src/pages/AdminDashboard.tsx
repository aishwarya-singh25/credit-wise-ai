import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ConversationListItem, MetricsOverview } from "../api/client";
import ConversationsTable from "../components/ConversationsTable";
import ConversationsTrend from "../components/ConversationsTrend";
import MetricsCards from "../components/MetricsCards";

export default function AdminDashboard() {
  const [metrics, setMetrics] = useState<MetricsOverview | null>(null);
  const [conversations, setConversations] = useState<ConversationListItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    Promise.all([
      api.get<MetricsOverview>("/admin/metrics/overview"),
      api.get<ConversationListItem[]>("/admin/conversations"),
    ])
      .then(([m, c]) => {
        setMetrics(m);
        setConversations(c);
      })
      .catch((err) => {
        if (String(err.message).startsWith("401")) {
          navigate("/admin/login");
        } else {
          setError("Could not load dashboard data.");
        }
      });
  }, [navigate]);

  async function handleLogout() {
    await api.post("/admin/auth/logout");
    navigate("/admin/login");
  }

  return (
    <div className="page page--admin">
      <header className="admin-header">
        <h1>CreditWise AI — Admin</h1>
        <button className="btn-secondary" onClick={handleLogout}>
          Log out
        </button>
      </header>

      {error && <div className="banner banner--error">{error}</div>}

      {metrics && (
        <>
          <MetricsCards metrics={metrics} />
          <ConversationsTrend data={metrics.conversations_per_day} />
        </>
      )}

      <section>
        <h2>Recent conversations</h2>
        <ConversationsTable conversations={conversations} />
      </section>
    </div>
  );
}

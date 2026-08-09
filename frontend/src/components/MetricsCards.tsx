import type { MetricsOverview } from "../api/client";

export default function MetricsCards({ metrics }: { metrics: MetricsOverview }) {
  const tiles: { label: string; value: string }[] = [
    { label: "Total conversations", value: String(metrics.total_conversations) },
    { label: "Active now", value: String(metrics.active_conversations) },
    { label: "Avg. turns / conversation", value: metrics.avg_turns.toFixed(1) },
    {
      label: "Avg. judge score",
      value: metrics.avg_overall_judge_score != null ? metrics.avg_overall_judge_score.toFixed(1) + " / 10" : "—",
    },
    { label: "Guardrail trigger rate", value: `${(metrics.guardrail_trigger_rate * 100).toFixed(1)}%` },
    {
      label: "Avg. response latency",
      value: metrics.avg_response_latency_ms != null ? `${Math.round(metrics.avg_response_latency_ms)} ms` : "—",
    },
    { label: "Text conversations", value: String(metrics.text_conversations) },
    { label: "Voice conversations", value: String(metrics.voice_conversations) },
  ];

  return (
    <div className="metrics-grid">
      {tiles.map((t) => (
        <div className="metric-tile" key={t.label}>
          <div className="metric-tile__value">{t.value}</div>
          <div className="metric-tile__label">{t.label}</div>
        </div>
      ))}
    </div>
  );
}

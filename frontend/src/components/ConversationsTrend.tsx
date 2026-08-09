export default function ConversationsTrend({ data }: { data: { date: string; count: number }[] }) {
  if (data.length === 0) return null;
  const max = Math.max(...data.map((d) => d.count), 1);

  return (
    <div className="trend-chart">
      <h2>Conversations, last 14 days</h2>
      <div className="trend-chart__bars">
        {data.map((d) => (
          <div className="trend-bar" key={d.date} title={`${d.date}: ${d.count}`}>
            <div className="trend-bar__fill" style={{ height: `${(d.count / max) * 100}%` }} />
            <div className="trend-bar__label">{d.date.slice(5)}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

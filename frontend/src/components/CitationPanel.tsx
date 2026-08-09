import type { Citation } from "../api/client";

export default function CitationPanel({ citations }: { citations: Citation[] }) {
  if (citations.length === 0) return null;
  return (
    <div className="citation-panel">
      <div className="citation-panel__title">Knowledge snippets used</div>
      <ul>
        {citations.map((c) => (
          <li key={c.chunk_id}>
            <strong>{c.card_name}</strong> — {c.chunk_type}
          </li>
        ))}
      </ul>
    </div>
  );
}

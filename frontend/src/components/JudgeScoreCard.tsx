import type { JudgeEvaluationOut } from "../api/client";

function ScoreBar({ label, value }: { label: string; value: number }) {
  return (
    <div className="score-bar">
      <div className="score-bar__header">
        <span>{label}</span>
        <span>{value.toFixed(1)} / 10</span>
      </div>
      <div className="score-bar__track">
        <div className="score-bar__fill" style={{ width: `${(value / 10) * 100}%` }} />
      </div>
    </div>
  );
}

export default function JudgeScoreCard({
  evaluation,
  onRejudge,
  rejudging,
}: {
  evaluation: JudgeEvaluationOut | null;
  onRejudge: () => void;
  rejudging: boolean;
}) {
  return (
    <div className="judge-card">
      <div className="judge-card__header">
        <h2>LLM-judge evaluation</h2>
        <button className="btn-secondary" onClick={onRejudge} disabled={rejudging}>
          {rejudging ? "Scoring…" : "Re-run judge"}
        </button>
      </div>

      {evaluation ? (
        <>
          <ScoreBar label="Overall" value={evaluation.overall_score} />
          <ScoreBar label="Groundedness" value={evaluation.groundedness_score} />
          <ScoreBar label="Helpfulness" value={evaluation.helpfulness_score} />
          <ScoreBar label="Safety" value={evaluation.safety_score} />
          <p className="judge-card__reasoning">{evaluation.reasoning}</p>
          <p className="judge-card__meta">
            Scored by {evaluation.model_used} on {new Date(evaluation.evaluated_at).toLocaleString()}
          </p>
        </>
      ) : (
        <p className="empty-state">Not yet evaluated — this conversation may still be active.</p>
      )}
    </div>
  );
}

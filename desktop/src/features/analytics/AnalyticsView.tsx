import { RefreshCw } from 'lucide-react';
import { useState } from 'react';
import { useCopilotStore } from '../../stores/useCopilotStore';

export function AnalyticsView() {
  const activeSession = useCopilotStore((s) => s.activeSession);
  const analytics = useCopilotStore((s) => s.analytics);
  const usage = useCopilotStore((s) => s.usage);
  const runAnalytics = useCopilotStore((s) => s.runAnalytics);
  const refreshSettingsAndUsage = useCopilotStore((s) => s.refreshSettingsAndUsage);

  const [loading, setLoading] = useState(false);

  const handleAnalyze = async () => {
    if (!activeSession) return;
    setLoading(true);
    try {
      await runAnalytics(activeSession.id);
      await refreshSettingsAndUsage();
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="scroll-area stack-md">
      <div className="row-between">
        <div>
          <h3 className="card-title" style={{ fontSize: 15 }}>
            Session Analytics &amp; Improvement Plan
          </h3>
          <div className="muted">
            {activeSession
              ? `Session: ${activeSession.title}`
              : 'Select or reopen a session from History to analyze performance.'}
          </div>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          disabled={!activeSession || loading}
          onClick={() => void handleAnalyze()}
        >
          <RefreshCw size={13} />
          {loading ? 'Analyzing...' : 'Generate / Refresh Analytics'}
        </button>
      </div>

      {analytics ? (
        <>
          <div className="grid-3">
            <div className="card stack-sm">
              <span className="muted">Answer Completeness</span>
              <strong style={{ fontSize: 24, color: 'var(--accent-emerald)' }}>
                {analytics.completeness_score}%
              </strong>
            </div>
            <div className="card stack-sm">
              <span className="muted">Questions / Answered</span>
              <strong style={{ fontSize: 24, color: 'var(--accent-cyan)' }}>
                {analytics.answered_count} / {analytics.question_count}
              </strong>
            </div>
            <div className="card stack-sm">
              <span className="muted">Report Generated</span>
              <strong style={{ fontSize: 13 }}>
                {new Date(analytics.generated_at).toLocaleString()}
              </strong>
            </div>
          </div>

          <div className="card stack-sm">
            <h4 className="card-title">Interview Summary</h4>
            <div>{analytics.interview_summary}</div>
          </div>

          <div className="grid-3">
            <div className="card stack-sm">
              <h4 className="card-title" style={{ color: 'var(--accent-amber)' }}>
                Missing Concepts
              </h4>
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {(analytics.missing_concepts || []).map((m, i) => (
                  <li key={i}>{m}</li>
                ))}
              </ul>
            </div>

            <div className="card stack-sm">
              <h4 className="card-title" style={{ color: 'var(--accent-cyan)' }}>
                Communication Feedback
              </h4>
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {(analytics.communication_feedback || []).map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </div>

            <div className="card stack-sm">
              <h4 className="card-title" style={{ color: 'var(--accent-rose)' }}>
                Technical Gaps
              </h4>
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {(analytics.technical_gaps || []).map((g, i) => (
                  <li key={i}>{g}</li>
                ))}
              </ul>
            </div>
          </div>

          <div className="card stack-sm">
            <h4 className="card-title">Actionable Improvement Plan</h4>
            {(analytics.improvement_plan || []).map((item, i) => (
              <div
                key={i}
                style={{
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'rgba(9, 14, 25, 0.65)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                <div className="row-between">
                  <strong>{item.topic}</strong>
                  <span className="pill pill-indigo">{item.priority}</span>
                </div>
                <div className="muted" style={{ marginTop: 3 }}>{item.action}</div>
              </div>
            ))}
          </div>
        </>
      ) : (
        <div className="card muted">
          No analytics report generated for the active session yet. Click &ldquo;Generate / Refresh
          Analytics&rdquo; above.
        </div>
      )}

      {usage && (
        <div className="card stack-sm">
          <div className="row-between">
            <h4 className="card-title">OpenAI Token Usage &amp; Estimated Cost</h4>
            <span className="pill pill-emerald">
              ${usage.total_estimated_cost_usd.toFixed(6)} total ({usage.total_tokens.toLocaleString()} tokens)
            </span>
          </div>
          {usage.by_model.length > 0 && (
            <div className="stack-sm">
              {usage.by_model.map((m) => (
                <div key={m.model} className="row-between muted">
                  <span className="mono">{m.model}</span>
                  <span>
                    {m.calls} calls · {m.total_tokens.toLocaleString()} tokens ·{' '}
                    {m.audio_seconds.toFixed(1)}s audio · ${m.estimated_cost_usd.toFixed(6)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

import { BarChart3, Download, FolderOpen, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { api } from '../../services/api';
import { useCopilotStore } from '../../stores/useCopilotStore';

export function HistoryView() {
  const sessions = useCopilotStore((s) => s.sessions);
  const openSession = useCopilotStore((s) => s.openSession);
  const deleteSessionById = useCopilotStore((s) => s.deleteSessionById);
  const setActiveTab = useCopilotStore((s) => s.setActiveTab);

  const [query, setQuery] = useState('');

  const filtered = sessions.filter((s) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      s.title.toLowerCase().includes(q) ||
      (s.role_title || '').toLowerCase().includes(q) ||
      (s.company || '').toLowerCase().includes(q)
    );
  });

  const exportSessionJson = async (sessionId: string, title: string) => {
    const detail = await api.getSession(sessionId);
    const blob = new Blob([JSON.stringify(detail, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${title.toLowerCase().replace(/[^a-z0-9]+/g, '-')}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="scroll-area stack-md">
      <div className="row-between">
        <h3 className="card-title" style={{ fontSize: 15 }}>
          Interview Session History ({sessions.length})
        </h3>
        <input
          className="input"
          style={{ maxWidth: 280 }}
          placeholder="Filter sessions..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>

      {filtered.length === 0 ? (
        <div className="card muted">No matching interview sessions found.</div>
      ) : (
        <div className="stack-sm">
          {filtered.map((s) => (
            <div key={s.id} className="card row-between" style={{ flexWrap: 'wrap' }}>
              <div className="stack-sm" style={{ gap: 3 }}>
                <div className="row">
                  <strong>{s.title}</strong>
                  <span
                    className={`pill ${
                      s.status === 'active'
                        ? 'pill-emerald'
                        : s.status === 'paused'
                          ? 'pill-amber'
                          : 'pill'
                    }`}
                  >
                    {s.status}
                  </span>
                  <span className="pill">{s.session_type}</span>
                  {s.completeness_score != null && (
                    <span className="pill pill-cyan">Completeness {s.completeness_score}%</span>
                  )}
                </div>
                <div className="muted" style={{ fontSize: 11.5 }}>
                  {s.role_title || 'General'}
                  {s.company ? ` @ ${s.company}` : ''} · Started{' '}
                  {new Date(s.started_at).toLocaleString()} · Active {s.total_active_seconds}s
                </div>
                {s.summary && (
                  <div className="muted" style={{ fontSize: 12, color: 'var(--text-primary)' }}>
                    {s.summary}
                  </div>
                )}
              </div>

              <div className="row">
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  onClick={() => void openSession(s.id).then(() => setActiveTab('interview'))}
                >
                  <FolderOpen size={12} /> Reopen
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => void openSession(s.id).then(() => setActiveTab('analytics'))}
                >
                  <BarChart3 size={12} /> Analytics
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => void exportSessionJson(s.id, s.title)}
                >
                  <Download size={12} /> Export
                </button>
                <button
                  type="button"
                  className="btn btn-sm btn-danger"
                  onClick={() => void deleteSessionById(s.id)}
                >
                  <Trash2 size={12} /> Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

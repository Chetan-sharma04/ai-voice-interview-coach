import { Activity, Cpu, Database, Play, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { useCopilotStore } from '../../stores/useCopilotStore';
import type { SessionType } from '../../types';

export function DashboardView() {
  const health = useCopilotStore((s) => s.health);
  const settings = useCopilotStore((s) => s.settings);
  const permissions = useCopilotStore((s) => s.permissions);
  const sessions = useCopilotStore((s) => s.sessions);
  const profiles = useCopilotStore((s) => s.profiles);
  const usage = useCopilotStore((s) => s.usage);
  const startSession = useCopilotStore((s) => s.startSession);
  const openSession = useCopilotStore((s) => s.openSession);
  const setActiveTab = useCopilotStore((s) => s.setActiveTab);

  const [title, setTitle] = useState('Principal AI Architect Interview Practice');
  const [roleTitle, setRoleTitle] = useState('Principal AI Architect');
  const [company, setCompany] = useState('');
  const [sessionType, setSessionType] = useState<SessionType>('mixed');
  const [consent, setConsent] = useState(true);
  const [busy, setBusy] = useState(false);

  const handleStart = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setBusy(true);
    try {
      await startSession({
        title: title.trim(),
        role_title: roleTitle.trim() || undefined,
        company: company.trim() || undefined,
        session_type: sessionType,
        audio_consent_granted: consent,
      });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="scroll-area stack-md">
      <div className="grid-4">
        <div className="card stack-sm">
          <div className="row-between">
            <span className="muted">Local Backend</span>
            <Activity size={15} color={health?.status === 'ok' ? 'var(--accent-emerald)' : 'var(--accent-rose)'} />
          </div>
          <strong style={{ fontSize: 16 }}>
            {health?.status === 'ok' ? 'Connected (127.0.0.1:8765)' : 'Disconnected'}
          </strong>
          <span className="muted">
            SQLite: {health?.database ? 'OK' : 'Offline'} · ChromaDB: {health?.chroma ? 'OK' : 'Offline'}
          </span>
        </div>

        <div className="card stack-sm">
          <div className="row-between">
            <span className="muted">OpenAI Responses API</span>
            <Cpu size={15} color={settings?.openai_configured ? 'var(--accent-cyan)' : 'var(--accent-amber)'} />
          </div>
          <strong style={{ fontSize: 16 }}>
            {settings?.openai_configured ? 'Configured' : 'API Key Needed'}
          </strong>
          <span className="muted">
            Model: {settings?.openai_responses_model || 'gpt-4o'}
          </span>
        </div>

        <div className="card stack-sm">
          <div className="row-between">
            <span className="muted">macOS Audio Permissions</span>
            <ShieldCheck size={15} color="var(--accent-indigo)" />
          </div>
          <strong style={{ fontSize: 16 }}>
            Mic: {permissions?.microphone || 'browser'}
          </strong>
          <span className="muted">
            System Tap: {permissions?.system_audio || 'n/a'} · Raw Audio Retained: 0 bytes
          </span>
        </div>

        <div className="card stack-sm">
          <div className="row-between">
            <span className="muted">Knowledge &amp; Usage</span>
            <Database size={15} color="var(--accent-emerald)" />
          </div>
          <strong style={{ fontSize: 16 }}>{profiles.length} Project Profiles</strong>
          <span className="muted">
            {usage ? `${usage.total_tokens.toLocaleString()} tokens ($${usage.total_estimated_cost_usd.toFixed(4)})` : '0 tokens'}
          </span>
        </div>
      </div>

      <div className="grid-2">
        <form className="card stack-md" onSubmit={(e) => void handleStart(e)}>
          <div className="card-header" style={{ marginBottom: 0 }}>
            <h3 className="card-title">Start Interview / Practice Session</h3>
            <span className="pill pill-cyan">Local-First</span>
          </div>

          <div>
            <label className="label" htmlFor="dash-title">Session Title</label>
            <input
              id="dash-title"
              className="input"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
          </div>

          <div className="grid-2">
            <div>
              <label className="label" htmlFor="dash-role">Target Role</label>
              <input
                id="dash-role"
                className="input"
                value={roleTitle}
                onChange={(e) => setRoleTitle(e.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="dash-company">Company (Optional)</label>
              <input
                id="dash-company"
                className="input"
                placeholder="e.g. Enterprise AI Team"
                value={company}
                onChange={(e) => setCompany(e.target.value)}
              />
            </div>
          </div>

          <div>
            <label className="label" htmlFor="dash-type">Session Focus</label>
            <select
              id="dash-type"
              className="select"
              value={sessionType}
              onChange={(e) => setSessionType(e.target.value as SessionType)}
            >
              <option value="mixed">Mixed (Technical + Coding + System Design + HR)</option>
              <option value="technical">Technical Architecture &amp; AI/RAG</option>
              <option value="coding">Coding (Python, SQL, Algorithms, Debugging)</option>
              <option value="system_design">System Design &amp; Mermaid Blueprints</option>
              <option value="hr">Behavioral / HR (STAR)</option>
            </select>
          </div>

          <label className="row" style={{ cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            <span className="muted">
              I grant explicit audio consent (processed in memory, discarded immediately after STT;
              transcripts/audio sent to OpenAI when enabled).
            </span>
          </label>

          <div className="row">
            <button type="submit" className="btn btn-primary" disabled={busy || !health}>
              <Play size={14} />
              {busy ? 'Starting...' : 'Start Session'}
            </button>
            {!settings?.openai_configured && (
              <button
                type="button"
                className="btn"
                onClick={() => setActiveTab('settings')}
              >
                Configure OpenAI Key
              </button>
            )}
          </div>
        </form>

        <div className="card stack-md">
          <div className="card-header" style={{ marginBottom: 0 }}>
            <h3 className="card-title">Recent Sessions</h3>
            <button type="button" className="btn btn-sm" onClick={() => setActiveTab('history')}>
              View All
            </button>
          </div>

          {sessions.length === 0 ? (
            <div className="muted">
              No sessions recorded yet. Start a new session on the left or upload your Resume / JD
              in Knowledge Base.
            </div>
          ) : (
            <div className="stack-sm">
              {sessions.slice(0, 5).map((s) => (
                <div
                  key={s.id}
                  className="row-between"
                  style={{
                    padding: '8px 10px',
                    borderRadius: 8,
                    background: 'rgba(9, 14, 25, 0.65)',
                    border: '1px solid var(--border-subtle)',
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {s.title}
                    </div>
                    <div className="muted" style={{ fontSize: 11 }}>
                      {s.session_type} · {s.status}
                      {s.completeness_score != null ? ` · Score ${s.completeness_score}%` : ''}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      void openSession(s.id).then(() => setActiveTab('interview'));
                    }}
                  >
                    Open
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

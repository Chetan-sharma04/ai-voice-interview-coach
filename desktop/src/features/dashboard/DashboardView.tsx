import { Activity, Cpu, Database, Play, ShieldCheck, Upload } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '../../services/api';
import { useCopilotStore } from '../../stores/useCopilotStore';
import type { SessionType } from '../../types';
import { DIFFICULTY_OPTIONS } from '../../utils/questionMeta';

export function DashboardView() {
  const health = useCopilotStore((s) => s.health);
  const settings = useCopilotStore((s) => s.settings);
  const permissions = useCopilotStore((s) => s.permissions);
  const sessions = useCopilotStore((s) => s.sessions);
  const documents = useCopilotStore((s) => s.documents);
  const profiles = useCopilotStore((s) => s.profiles);
  const usage = useCopilotStore((s) => s.usage);
  const startSession = useCopilotStore((s) => s.startSession);
  const prepareMockInterview = useCopilotStore((s) => s.prepareMockInterview);
  const openSession = useCopilotStore((s) => s.openSession);
  const refreshKnowledge = useCopilotStore((s) => s.refreshKnowledge);
  const setActiveTab = useCopilotStore((s) => s.setActiveTab);
  const plannedQuestionCount = useCopilotStore((s) => s.plannedQuestionCount);
  const setPlannedQuestionCount = useCopilotStore((s) => s.setPlannedQuestionCount);
  const selectedDifficulty = useCopilotStore((s) => s.selectedDifficulty);
  const setSelectedDifficulty = useCopilotStore((s) => s.setSelectedDifficulty);

  const [title, setTitle] = useState('AI & Engineering Mock Interview');
  const [roleTitle, setRoleTitle] = useState('Senior Software / AI Engineer');
  const [company, setCompany] = useState('');
  const [sessionType, setSessionType] = useState<SessionType>('mixed');
  const [countDraft, setCountDraft] = useState(String(plannedQuestionCount));
  const [jdText, setJdText] = useState('');
  const [autoPrepare, setAutoPrepare] = useState(true);
  const [consent, setConsent] = useState(true);
  const [busy, setBusy] = useState(false);
  const [prepStatus, setPrepStatus] = useState<string | null>(null);

  useEffect(() => {
    setCountDraft(String(plannedQuestionCount));
  }, [plannedQuestionCount]);

  const jdCount = documents.filter((d) => d.doc_category === 'job_description').length;
  const resumeCount = documents.filter((d) => d.doc_category === 'resume').length;

  const handleQuickUpload = async (
    e: React.ChangeEvent<HTMLInputElement>,
    category: 'resume' | 'job_description'
  ) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const doc = await api.uploadDocument(file, category, file.name);
      await refreshKnowledge();
      const projNote =
        doc.extracted_projects_count && doc.extracted_projects_count > 0
          ? ` · Auto-extracted ${doc.extracted_projects_count} project(s): ${doc.extracted_project_names?.join(', ')}`
          : '';
      setPrepStatus(
        `Indexed ${category === 'resume' ? 'Resume' : 'Job Description'}: ${doc.filename} (${doc.chunk_count} chunks)${projNote}`
      );
    } catch (err) {
      setPrepStatus(`Upload error: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      e.target.value = '';
    }
  };

  const handleStart = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setBusy(true);
    setPrepStatus(null);
    try {
      await startSession({
        title: title.trim(),
        role_title: roleTitle.trim() || undefined,
        company: company.trim() || undefined,
        session_type: sessionType,
        audio_consent_granted: consent,
      });

      if (autoPrepare && settings?.openai_configured) {
        try {
          await prepareMockInterview({
            count: plannedQuestionCount,
            difficulty: selectedDifficulty,
            job_description_text: jdText.trim() || undefined,
            speak_first: settings.auto_speak_questions ?? true,
            voice: settings.openai_tts_voice || 'coral',
          });
        } catch (err) {
          useCopilotStore.setState({
            bannerError: `Interview prep error: ${err instanceof Error ? err.message : String(err)}`,
          });
        }
      }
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
            <span className="muted">AI Voice &amp; Grader</span>
            <Cpu size={15} color={settings?.openai_configured ? 'var(--accent-cyan)' : 'var(--accent-amber)'} />
          </div>
          <strong style={{ fontSize: 16 }}>
            {settings?.openai_configured ? 'Configured' : 'API Key Needed'}
          </strong>
          <span className="muted">
            Model: {settings?.openai_responses_model || 'gpt-4o'} · Voice:{' '}
            {settings?.openai_tts_voice || 'coral'}
          </span>
        </div>

        <div className="card stack-sm">
          <div className="row-between">
            <span className="muted">Microphone Privacy</span>
            <ShieldCheck size={15} color="var(--accent-indigo)" />
          </div>
          <strong style={{ fontSize: 16 }}>
            Mic: {permissions?.microphone || 'browser'}
          </strong>
          <span className="muted">
            Raw Audio Retained: 0 bytes · Spoken in RAM only
          </span>
        </div>

        <div className="card stack-sm">
          <div className="row-between">
            <span className="muted">Dossier &amp; Usage</span>
            <Database size={15} color="var(--accent-emerald)" />
          </div>
          <strong style={{ fontSize: 16 }}>
            {documents.length} Docs · {profiles.length} Projects
          </strong>
          <span className="muted">
            Resume: {resumeCount} · JD: {jdCount} ·{' '}
            {usage ? `${usage.total_tokens.toLocaleString()} tok ($${usage.total_estimated_cost_usd.toFixed(4)})` : '0 tok'}
          </span>
        </div>
      </div>

      {prepStatus && (
        <div className="card" style={{ borderColor: 'var(--accent-cyan)', padding: '8px 12px' }}>
          {prepStatus}
        </div>
      )}

      <div className="grid-2">
        <form className="card stack-md" onSubmit={(e) => void handleStart(e)}>
          <div className="card-header" style={{ marginBottom: 0 }}>
            <h3 className="card-title">Start AI Voice Mock Interview</h3>
            <span className="pill pill-cyan">Resume + JD Driven</span>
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
                placeholder="e.g. Acme Corp / Target Company"
                value={company}
                onChange={(e) => setCompany(e.target.value)}
              />
            </div>
          </div>

          <div className="grid-2">
            <div>
              <label className="label" htmlFor="dash-type">Session Focus</label>
              <select
                id="dash-type"
                className="select"
                value={sessionType}
                onChange={(e) => setSessionType(e.target.value as SessionType)}
              >
                <option value="mixed">Mixed (Resume + JD + Architecture + Coding + HR)</option>
                <option value="technical">Technical Architecture &amp; AI/RAG</option>
                <option value="coding">Coding (Python, SQL, Algorithms, Debugging)</option>
                <option value="system_design">System Design &amp; Mermaid Blueprints</option>
                <option value="hr">Behavioral / HR (STAR)</option>
              </select>
            </div>
            <div>
              <label className="label" htmlFor="dash-qcount">Number of Questions (1–30)</label>
              <input
                id="dash-qcount"
                type="number"
                min={1}
                max={30}
                className="input"
                value={countDraft}
                onChange={(e) => {
                  const raw = e.target.value;
                  setCountDraft(raw);
                  const parsed = Number.parseInt(raw, 10);
                  if (Number.isFinite(parsed) && parsed >= 1) {
                    setPlannedQuestionCount(parsed);
                  }
                }}
                onBlur={() => setCountDraft(String(plannedQuestionCount))}
              />
            </div>
          </div>

          <div>
            <span className="label" style={{ display: 'block' }}>Question Difficulty</span>
            <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>
              {DIFFICULTY_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className={`btn btn-sm ${selectedDifficulty === opt.value ? 'btn-primary' : ''}`}
                  title={opt.title}
                  onClick={() => setSelectedDifficulty(opt.value)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="row-between" style={{ marginBottom: 4 }}>
              <label className="label" htmlFor="dash-jd" style={{ marginBottom: 0 }}>
                Target Job Description (Paste JD here or upload files)
              </label>
              <div className="row">
                <label className="btn btn-sm" style={{ cursor: 'pointer', padding: '2px 7px', fontSize: 11 }}>
                  <Upload size={11} /> Resume PDF
                  <input
                    type="file"
                    accept=".pdf,.docx,.md,.txt"
                    style={{ display: 'none' }}
                    onChange={(e) => void handleQuickUpload(e, 'resume')}
                  />
                </label>
                <label className="btn btn-sm" style={{ cursor: 'pointer', padding: '2px 7px', fontSize: 11 }}>
                  <Upload size={11} /> JD PDF
                  <input
                    type="file"
                    accept=".pdf,.docx,.md,.txt"
                    style={{ display: 'none' }}
                    onChange={(e) => void handleQuickUpload(e, 'job_description')}
                  />
                </label>
              </div>
            </div>
            <textarea
              id="dash-jd"
              className="textarea"
              style={{ minHeight: 74 }}
              placeholder={
                jdCount > 0
                  ? `${jdCount} Job Description doc(s) already indexed in Knowledge Base. Paste an additional JD here if testing a new role...`
                  : 'Paste the Job Description text here so AI analyzes requirements against your Resume and prepares tailored mock questions...'
              }
              value={jdText}
              onChange={(e) => setJdText(e.target.value)}
            />
          </div>

          <label className="row" style={{ cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={autoPrepare}
              onChange={(e) => setAutoPrepare(e.target.checked)}
            />
            <span className="muted">
              Automatically analyze uploaded Resume, JD &amp; Portfolio docs to prepare{' '}
              {plannedQuestionCount} tailored {selectedDifficulty === 'default' ? 'mixed-difficulty' : selectedDifficulty}{' '}
              questions and speak Question 1 aloud.
            </span>
          </label>

          <label className="row" style={{ cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            <span className="muted">
              I grant explicit audio consent (processed in memory, discarded immediately after STT;
              transcripts/audio processed by OpenAI when enabled).
            </span>
          </label>

          <div className="row">
            <button type="submit" className="btn btn-primary" disabled={busy || !health}>
              <Play size={14} />
              {busy ? 'Analyzing Docs & Preparing AI Questions...' : 'Start Session'}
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
            <h3 className="card-title">Recent Practice Sessions</h3>
            <button type="button" className="btn btn-sm" onClick={() => setActiveTab('history')}>
              View All
            </button>
          </div>

          {sessions.length === 0 ? (
            <div className="muted">
              No sessions recorded yet. Upload or paste your Resume &amp; JD on the left and start an AI Voice Mock Interview.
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

import { Send } from 'lucide-react';
import { useState } from 'react';
import { api } from '../../services/api';
import { useCopilotStore } from '../../stores/useCopilotStore';

export function TranscriptionPanel() {
  const activeSession = useCopilotStore((s) => s.activeSession);
  const partialTranscripts = useCopilotStore((s) => s.partialTranscripts);
  const [speaker, setSpeaker] = useState<'interviewer' | 'candidate'>('interviewer');
  const [line, setLine] = useState('');
  const [sending, setSending] = useState(false);

  if (!activeSession) {
    return <div className="muted">Start or open a session to view live transcripts.</div>;
  }

  const submitLine = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!line.trim()) return;
    setSending(true);
    try {
      await api.ingestTranscriptLine(activeSession.id, {
        source: speaker === 'interviewer' ? 'system_audio' : 'microphone',
        speaker_label: speaker,
        text: line.trim(),
        is_final: true,
        auto_generate_answer: speaker === 'interviewer',
      });
      setLine('');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="stack-sm" style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      <div style={{ flex: 1, overflowY: 'auto' }} className="stack-sm">
        {activeSession.transcripts.length === 0 &&
        !partialTranscripts.system_audio &&
        !partialTranscripts.microphone ? (
          <div className="muted">
            Listening for live speech... Enable Mic or System Audio above, or enter a practice
            question below.
          </div>
        ) : (
          activeSession.transcripts.map((t) => (
            <div
              key={t.id}
              style={{
                padding: '7px 9px',
                borderRadius: 8,
                background:
                  t.speaker_label === 'interviewer'
                    ? 'rgba(56, 189, 248, 0.09)'
                    : 'rgba(52, 211, 153, 0.09)',
                border: '1px solid var(--border-subtle)',
              }}
            >
              <div className="row-between" style={{ marginBottom: 3 }}>
                <span
                  className={`pill ${t.speaker_label === 'interviewer' ? 'pill-cyan' : 'pill-emerald'}`}
                >
                  {t.speaker_label}
                </span>
                <span className="muted" style={{ fontSize: 10.5 }}>
                  {new Date(t.created_at).toLocaleTimeString()}
                </span>
              </div>
              <div style={{ fontSize: 12.5 }}>{t.text}</div>
            </div>
          ))
        )}

        {partialTranscripts.system_audio && (
          <div
            style={{
              padding: '7px 9px',
              borderRadius: 8,
              border: '1px dashed var(--accent-cyan)',
              opacity: 0.9,
            }}
          >
            <span className="pill pill-cyan">interviewer (live)</span>
            <div style={{ marginTop: 4 }}>{partialTranscripts.system_audio}</div>
          </div>
        )}
        {partialTranscripts.microphone && (
          <div
            style={{
              padding: '7px 9px',
              borderRadius: 8,
              border: '1px dashed var(--accent-emerald)',
              opacity: 0.9,
            }}
          >
            <span className="pill pill-emerald">candidate (live)</span>
            <div style={{ marginTop: 4 }}>{partialTranscripts.microphone}</div>
          </div>
        )}
      </div>

      <form
        onSubmit={(e) => void submitLine(e)}
        className="stack-sm"
        style={{ paddingTop: 6, borderTop: '1px solid var(--border-subtle)' }}
      >
        <div className="row">
          <select
            className="select"
            style={{ width: 110 }}
            value={speaker}
            onChange={(e) => setSpeaker(e.target.value as 'interviewer' | 'candidate')}
          >
            <option value="interviewer">Interviewer</option>
            <option value="candidate">Candidate</option>
          </select>
          <input
            className="input"
            placeholder="Practice prompt or manual turn..."
            value={line}
            onChange={(e) => setLine(e.target.value)}
          />
          <button type="submit" className="btn btn-primary btn-sm" disabled={sending || !line.trim()}>
            <Send size={12} />
          </button>
        </div>
      </form>
    </div>
  );
}

import { ShieldAlert } from 'lucide-react';
import { api } from '../services/api';
import { useCopilotStore } from '../stores/useCopilotStore';

export function ConsentModal() {
  const open = useCopilotStore((s) => s.consentModalOpen);
  const setOpen = useCopilotStore((s) => s.setConsentModalOpen);
  const activeSession = useCopilotStore((s) => s.activeSession);

  if (!open || !activeSession) return null;

  const handleConfirm = async () => {
    const updated = await api.updateSession(activeSession.id, { audio_consent_granted: true });
    useCopilotStore.setState((st) =>
      st.activeSession ? { activeSession: { ...st.activeSession, ...updated } } : st
    );
    setOpen(false);
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Audio Recording Consent">
      <div className="modal-card stack-md">
        <div className="row">
          <ShieldAlert size={20} color="var(--accent-amber)" />
          <h3 style={{ margin: 0 }}>Explicit Audio Capture & Privacy Notice</h3>
        </div>
        <div className="stack-sm muted" style={{ color: 'var(--text-primary)' }}>
          <p style={{ margin: 0 }}>
            Enabling microphone capture for voice mock practice processes your speech strictly in
            transient in-memory buffers and immediately discards raw audio after transcription.
          </p>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            <li>No raw audio files (.wav/.pcm/.mp3) are ever saved locally.</li>
            <li>
              Audio chunks and transcript text submitted for STT, AI voice TTS, and answer grading
              are processed over TLS by the OpenAI API.
            </li>
            <li>
              Built strictly for transparent mock interview coaching with visible recording
              indicators.
            </li>
          </ul>
        </div>
        <div className="row" style={{ justifyContent: 'flex-end' }}>
          <button type="button" className="btn" onClick={() => setOpen(false)}>
            Cancel
          </button>
          <button type="button" className="btn btn-primary" onClick={() => void handleConfirm()}>
            I Understand &amp; Grant Consent
          </button>
        </div>
      </div>
    </div>
  );
}

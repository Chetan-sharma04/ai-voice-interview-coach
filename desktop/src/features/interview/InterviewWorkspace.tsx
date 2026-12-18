import {
  Camera,
  Mic,
  MicOff,
  Pause,
  Play,
  Plus,
  Send,
  Sparkles,
  Square,
  StickyNote,
  Trash2,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { useState } from 'react';
import { api } from '../../services/api';
import { useCopilotStore } from '../../stores/useCopilotStore';
import { AnswerEnginePanel } from '../answers/AnswerEnginePanel';

export function InterviewWorkspace() {
  const activeSession = useCopilotStore((s) => s.activeSession);
  const compactMode = useCopilotStore((s) => s.compactMode);
  const selectedQuestionId = useCopilotStore((s) => s.selectedQuestionId);
  const streamingTextByQuestion = useCopilotStore((s) => s.streamingTextByQuestion);
  const wsConnected = useCopilotStore((s) => s.wsConnected);
  const settings = useCopilotStore((s) => s.settings);
  const audioDevices = useCopilotStore((s) => s.audioDevices);
  const audioStatus = useCopilotStore((s) => s.audioStatus);
  const micCapturing = useCopilotStore((s) => s.micCapturing);
  const sysCapturing = useCopilotStore((s) => s.sysCapturing);
  const micTranscribing = useCopilotStore((s) => s.micTranscribing);
  const partialTranscripts = useCopilotStore((s) => s.partialTranscripts);
  const composerDraft = useCopilotStore((s) => s.composerDraft);

  const setSelectedQuestionId = useCopilotStore((s) => s.setSelectedQuestionId);
  const setComposerDraft = useCopilotStore((s) => s.setComposerDraft);
  const setMicCapturing = useCopilotStore((s) => s.setMicCapturing);
  const setSysCapturing = useCopilotStore((s) => s.setSysCapturing);
  const setMicTranscribing = useCopilotStore((s) => s.setMicTranscribing);
  const setConsentModalOpen = useCopilotStore((s) => s.setConsentModalOpen);
  const setAudioError = useCopilotStore((s) => s.setAudioError);
  const clearError = useCopilotStore((s) => s.clearError);
  const sendWsCommand = useCopilotStore((s) => s.sendWsCommand);
  const pauseActiveSession = useCopilotStore((s) => s.pauseActiveSession);
  const resumeActiveSession = useCopilotStore((s) => s.resumeActiveSession);
  const stopActiveSession = useCopilotStore((s) => s.stopActiveSession);
  const askManualQuestion = useCopilotStore((s) => s.askManualQuestion);
  const askVisionQuestion = useCopilotStore((s) => s.askVisionQuestion);
  const triggerAnswerForQuestion = useCopilotStore((s) => s.triggerAnswerForQuestion);
  const addNote = useCopilotStore((s) => s.addNote);
  const removeNote = useCopilotStore((s) => s.removeNote);
  const runAnalytics = useCopilotStore((s) => s.runAnalytics);
  const refreshSettingsAndUsage = useCopilotStore((s) => s.refreshSettingsAndUsage);
  const setActiveTab = useCopilotStore((s) => s.setActiveTab);

  const [showNotes, setShowNotes] = useState(false);
  const [noteInput, setNoteInput] = useState('');
  const [capturingScreen, setCapturingScreen] = useState(false);
  const [sending, setSending] = useState(false);

  if (!activeSession) {
    return (
      <div className="scroll-area">
        <div className="card stack-md">
          <h3 className="card-title">No Active Interview Session</h3>
          <p className="muted" style={{ margin: 0 }}>
            Start a new interview session from the Dashboard or reopen a saved session from History.
          </p>
          <div className="row">
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setActiveTab('dashboard')}
            >
              Go to Dashboard
            </button>
            <button type="button" className="btn" onClick={() => setActiveTab('history')}>
              Open History
            </button>
          </div>
        </div>
      </div>
    );
  }

  const questions = activeSession.questions;
  const activeQuestion =
    questions.find((q) => q.id === selectedQuestionId) ||
    questions[questions.length - 1] ||
    null;

  const activeAnswer = activeQuestion
    ? [...activeSession.answers]
        .reverse()
        .find((a) => a.question_id === activeQuestion.id) || null
    : null;

  const autoAnswerEnabled = settings?.auto_generate_answers ?? true;
  const sysDevices = audioDevices.filter((d) => d.kind === 'system_audio');
  const sysStatus = audioStatus.system_audio;
  const micStatus = audioStatus.microphone;

  const toggleSource = async (
    source: 'microphone' | 'system_audio',
    autoGenerateMicAnswer = false
  ) => {
    const isMic = source === 'microphone';
    const currentlyOn = isMic ? micCapturing : sysCapturing;
    clearError();

    if (currentlyOn) {
      await window.copilotAPI?.audio.stopCapture(source);
      if (isMic) {
        setMicCapturing(false);
        setMicTranscribing(!autoGenerateMicAnswer);
      } else {
        setSysCapturing(false);
      }
      // Small yield so final stdout audio frames flush over IPC -> WS before control stop
      await new Promise((r) => setTimeout(r, 80));
      sendWsCommand('audio.control', {
        action: 'stop',
        source,
        auto_generate_answer: isMic ? autoGenerateMicAnswer : false,
      });
      if (isMic && !autoGenerateMicAnswer) {
        setTimeout(() => setMicTranscribing(false), 6000);
      }
      return;
    }

    if (activeSession.status !== 'active') {
      await resumeActiveSession();
    }

    const latest = useCopilotStore.getState().activeSession;
    if (!latest?.audio_consent_granted) {
      setConsentModalOpen(true);
      return;
    }
    if (!window.copilotAPI?.audio) {
      setAudioError({
        source,
        code: 'ELECTRON_IPC_UNAVAILABLE',
        message: 'Native macOS audio capture requires running inside the Electron desktop app.',
        recoverable: true,
      });
      return;
    }

    const deviceId = isMic ? settings?.mic_device_id : settings?.system_audio_device_id;
    const res = await window.copilotAPI.audio.startCapture(source, deviceId);
    if (res.started) {
      if (isMic) {
        setMicTranscribing(false);
        setMicCapturing(true);
      } else {
        setSysCapturing(true);
      }
    }
  };

  const changeSystemAudioBackend = async (deviceId: string) => {
    await api.updateSettings({ system_audio_device_id: deviceId || null });
    await refreshSettingsAndUsage();
    if (sysCapturing && window.copilotAPI?.audio) {
      await window.copilotAPI.audio.stopCapture('system_audio');
      const res = await window.copilotAPI.audio.startCapture('system_audio', deviceId || null);
      setSysCapturing(Boolean(res.started));
    }
  };

  const toggleAutoAnswer = async () => {
    await api.updateSettings({ auto_generate_answers: !autoAnswerEnabled });
    await refreshSettingsAndUsage();
  };

  const handleSend = async () => {
    if (micCapturing) {
      await toggleSource('microphone', true);
      if (composerDraft.trim()) {
        const text = composerDraft.trim();
        setComposerDraft('');
        await askManualQuestion({ question_text: text });
      }
      return;
    }

    const text = composerDraft.trim();
    if (!text) return;
    setSending(true);
    try {
      setComposerDraft('');
      await askManualQuestion({ question_text: text });
    } finally {
      setSending(false);
    }
  };

  const handleCaptureScreen = async () => {
    if (activeSession.status !== 'active') {
      await resumeActiveSession();
    }
    if (!window.copilotAPI?.screen?.capture) {
      setAudioError({
        source: 'pipeline',
        code: 'SCREEN_CAPTURE_UNAVAILABLE',
        message: 'Screen capture is only available in the macOS Electron app.',
        recoverable: true,
      });
      return;
    }
    setCapturingScreen(true);
    try {
      const cap = await window.copilotAPI.screen.capture();
      if (!cap.ok || !cap.imageBase64) {
        setAudioError({
          source: 'pipeline',
          code: 'PERMISSION_DENIED',
          message:
            cap.error ||
            'Could not capture screen. Enable Screen & System Audio Recording in System Settings.',
          recoverable: true,
        });
        return;
      }
      const hint = composerDraft.trim();
      if (hint) setComposerDraft('');
      await askVisionQuestion(cap.imageBase64, hint);
    } finally {
      setCapturingScreen(false);
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!noteInput.trim()) return;
    await addNote(noteInput.trim(), 'interview', activeQuestion?.id);
    setNoteInput('');
  };

  return (
    <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      {/* Clean Single Top Action Bar */}
      <div
        className="row-between"
        style={{
          padding: '8px 12px',
          borderBottom: '1px solid var(--border-subtle)',
          background: 'rgba(13, 20, 35, 0.85)',
          flexWrap: 'wrap',
          gap: 8,
        }}
      >
        <div className="row" style={{ flexWrap: 'wrap' }}>
          <strong style={{ fontSize: 13 }}>{activeSession.title}</strong>
          <span
            className={`pill ${
              activeSession.status === 'active'
                ? 'pill-emerald'
                : activeSession.status === 'paused'
                  ? 'pill-amber'
                  : 'pill'
            }`}
          >
            {activeSession.status.toUpperCase()}
          </span>
          <span className={`pill ${wsConnected ? 'pill-cyan' : 'pill-rose'}`}>
            {wsConnected ? 'Live' : 'Offline'}
          </span>
        </div>

        <div className="row" style={{ flexWrap: 'wrap' }}>
          {sysDevices.length > 0 && (
            <select
              className="select"
              style={{ width: 205, padding: '4px 8px', fontSize: 11.5 }}
              value={settings?.system_audio_device_id || 'macos-process-tap'}
              onChange={(e) => void changeSystemAudioBackend(e.target.value)}
              title="System Audio Source"
            >
              {sysDevices.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            className={`btn btn-sm ${sysCapturing ? 'btn-primary' : ''}`}
            onClick={() => void toggleSource('system_audio')}
            title="Listen continuously to Interviewer (Zoom / Meet / YouTube)"
          >
            {sysCapturing ? <Volume2 size={13} /> : <VolumeX size={13} />}
            {sysCapturing ? `Listening (${sysStatus.rms_db.toFixed(0)} dB)` : 'Listen Interviewer'}
          </button>

          <button
            type="button"
            className={`btn btn-sm ${autoAnswerEnabled ? 'pill-emerald' : ''}`}
            onClick={() => void toggleAutoAnswer()}
            title="Toggle automatic answer generation on detected interviewer questions"
          >
            Auto-Answer: {autoAnswerEnabled ? 'ON' : 'OFF'}
          </button>

          <button
            type="button"
            className={`btn btn-sm ${showNotes ? 'btn-primary' : ''}`}
            onClick={() => setShowNotes((v) => !v)}
          >
            <StickyNote size={12} /> Notes ({activeSession.notes.length})
          </button>

          {activeSession.status === 'active' ? (
            <button type="button" className="btn btn-sm" onClick={() => void pauseActiveSession()} title="Pause session">
              <Pause size={12} />
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={() => void resumeActiveSession()}
              title="Resume session"
            >
              <Play size={12} /> Resume
            </button>
          )}
          {activeSession.status !== 'stopped' && (
            <button type="button" className="btn btn-sm btn-danger" onClick={() => void stopActiveSession()}>
              <Square size={12} />
            </button>
          )}
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => void runAnalytics(activeSession.id).then(() => setActiveTab('analytics'))}
          >
            Summary
          </button>
        </div>
      </div>

      {/* Main 2-Pane ChatGPT-style Split Workspace */}
      <div className={`interview-split ${compactMode ? 'compact' : ''}`}>
        {/* Left Column: Conversation & Bottom ChatGPT-style Input Dock */}
        <div className="pane">
          <div className="pane-head">
            <strong style={{ fontSize: 12 }}>
              Live Transcript &amp; Questions ({questions.length})
            </strong>
            {sysCapturing && sysStatus.rms_db <= -95 && (
              <span className="pill pill-amber">0 dB signal</span>
            )}
          </div>

          <div className="pane-body stack-sm">
            {activeSession.transcripts.length === 0 &&
              questions.length === 0 &&
              !partialTranscripts.system_audio &&
              !partialTranscripts.microphone && (
                <div className="muted" style={{ padding: 6 }}>
                  Click <strong>Listen Interviewer</strong> to capture live call audio, click{' '}
                  <strong>Mic</strong> below to dictate like ChatGPT, or click{' '}
                  <strong>Capture Screen</strong> to solve an on-screen coding question.
                </div>
              )}

            {activeSession.transcripts.map((t) => {
              const linkedQ = questions.find((q) => q.transcript_id === t.id);
              const isSelected = linkedQ && linkedQ.id === activeQuestion?.id;
              return (
                <div
                  key={t.id}
                  style={{
                    padding: '8px 10px',
                    borderRadius: 9,
                    background:
                      t.speaker_label === 'interviewer'
                        ? 'rgba(56, 189, 248, 0.08)'
                        : 'rgba(52, 211, 153, 0.08)',
                    border: `1px solid ${
                      isSelected ? 'var(--accent-cyan)' : 'var(--border-subtle)'
                    }`,
                  }}
                >
                  <div className="row-between" style={{ marginBottom: 3 }}>
                    <span
                      className={`pill ${
                        t.speaker_label === 'interviewer' ? 'pill-cyan' : 'pill-emerald'
                      }`}
                    >
                      {t.speaker_label}
                    </span>
                    <div className="row">
                      {linkedQ ? (
                        <button
                          type="button"
                          className="btn btn-sm"
                          style={{ padding: '2px 7px', fontSize: 10.5 }}
                          onClick={() => void triggerAnswerForQuestion(linkedQ.id)}
                        >
                          <Sparkles size={10} /> Answer
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="btn btn-sm"
                          style={{ padding: '2px 7px', fontSize: 10.5 }}
                          onClick={() => void askManualQuestion({ question_text: t.text })}
                        >
                          <Sparkles size={10} /> Ask
                        </button>
                      )}
                    </div>
                  </div>
                  <div style={{ fontSize: 12.5 }}>{t.text}</div>
                </div>
              );
            })}

            {partialTranscripts.system_audio && (
              <div
                style={{
                  padding: '8px 10px',
                  borderRadius: 9,
                  border: '1px dashed var(--accent-cyan)',
                }}
              >
                <span className="pill pill-cyan">interviewer (speaking...)</span>
                <div style={{ marginTop: 4 }}>{partialTranscripts.system_audio}</div>
              </div>
            )}

            {partialTranscripts.microphone && (
              <div
                style={{
                  padding: '8px 10px',
                  borderRadius: 9,
                  border: '1px dashed var(--accent-emerald)',
                }}
              >
                <span className="pill pill-emerald">mic (listening...)</span>
                <div style={{ marginTop: 4 }}>{partialTranscripts.microphone}</div>
              </div>
            )}
          </div>

          {/* ChatGPT-style Bottom Composer Dock: Mic + Screen Capture + Send */}
          <div className="composer-dock">
            <textarea
              className="textarea"
              style={{ minHeight: 54, maxHeight: 120 }}
              placeholder={
                micCapturing
                  ? `Listening (${micStatus.rms_db.toFixed(0)} dBFS)... Speak, then click Stop & Send.`
                  : micTranscribing
                    ? 'Transcribing speech...'
                    : 'Speak with Mic, paste a question, or click Capture Screen...'
              }
              value={composerDraft}
              onChange={(e) => setComposerDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  void handleSend();
                }
              }}
            />

            <div className="row-between">
              <div className="row">
                <button
                  type="button"
                  className={`btn btn-sm ${micCapturing ? 'btn-danger' : ''}`}
                  onClick={() => void toggleSource('microphone', false)}
                  title="ChatGPT-style Mic: click to speak, click again to transcribe into box"
                >
                  {micCapturing ? <MicOff size={13} /> : <Mic size={13} />}
                  {micCapturing ? `Stop Mic (${micStatus.rms_db.toFixed(0)} dB)` : 'Mic'}
                </button>

                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={capturingScreen}
                  onClick={() => void handleCaptureScreen()}
                  title="Capture screen coding/technical question and solve automatically"
                >
                  <Camera size={13} />
                  {capturingScreen ? 'Capturing...' : 'Capture Screen'}
                </button>
              </div>

              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={sending || (!composerDraft.trim() && !micCapturing)}
                onClick={() => void handleSend()}
              >
                <Send size={13} />
                {micCapturing ? 'Stop & Send' : 'Send'}
              </button>
            </div>
          </div>
        </div>

        {/* Right Column: Clean ChatGPT-style Answer Block (+ optional Notes Drawer) */}
        <div className="pane">
          <div className="pane-head" style={{ flexWrap: 'wrap' }}>
            <div className="row" style={{ overflowX: 'auto', maxWidth: '100%' }}>
              {questions.length === 0 ? (
                <strong style={{ fontSize: 12 }}>AI Copilot Answer</strong>
              ) : (
                questions.slice(-5).map((q, idx) => (
                  <button
                    key={q.id}
                    type="button"
                    className={`btn btn-sm ${q.id === activeQuestion?.id ? 'btn-primary' : ''}`}
                    onClick={() => setSelectedQuestionId(q.id)}
                    title={q.question_text}
                  >
                    Q{questions.length - Math.min(5, questions.length) + idx + 1}:{' '}
                    {q.question_text.slice(0, 26)}
                    {q.question_text.length > 26 ? '...' : ''}
                  </button>
                ))
              )}
            </div>
          </div>

          <div className="pane-body stack-md">
            {showNotes && (
              <div className="card stack-sm" style={{ borderColor: 'var(--border-active)' }}>
                <div className="row-between">
                  <strong style={{ fontSize: 12 }}>Quick Session Notes</strong>
                  <button type="button" className="btn btn-sm" onClick={() => setShowNotes(false)}>
                    Close
                  </button>
                </div>
                <form onSubmit={(e) => void handleAddNote(e)} className="row">
                  <input
                    className="input"
                    placeholder="Add a reminder or interview note..."
                    value={noteInput}
                    onChange={(e) => setNoteInput(e.target.value)}
                  />
                  <button type="submit" className="btn btn-primary btn-sm" disabled={!noteInput.trim()}>
                    <Plus size={12} /> Save
                  </button>
                </form>
                {activeSession.notes.map((n) => (
                  <div key={n.id} className="row-between muted">
                    <span>{n.content}</span>
                    <button
                      type="button"
                      className="icon-btn"
                      onClick={() => void removeNote(n.id)}
                      aria-label="Delete note"
                    >
                      <Trash2 size={11} />
                    </button>
                  </div>
                ))}
              </div>
            )}

            <AnswerEnginePanel
              question={activeQuestion}
              answer={activeAnswer}
              streamingText={activeQuestion ? streamingTextByQuestion[activeQuestion.id] : undefined}
            />
          </div>
        </div>
      </div>
    </div>
  );
}

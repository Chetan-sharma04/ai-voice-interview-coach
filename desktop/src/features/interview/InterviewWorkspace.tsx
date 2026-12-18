import {
  BookOpen,
  Check,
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
import { useEffect, useRef, useState } from 'react';
import { api } from '../../services/api';
import { useCopilotStore } from '../../stores/useCopilotStore';
import type { QuestionDifficulty } from '../../types';
import {
  DIFFICULTY_OPTIONS,
  difficultyBadgeClass,
  formatDifficultyLabel,
  resolveQuestionDifficulty,
} from '../../utils/questionMeta';
import { AnswerEnginePanel } from '../answers/AnswerEnginePanel';

export function InterviewWorkspace() {
  const activeSession = useCopilotStore((s) => s.activeSession);
  const compactMode = useCopilotStore((s) => s.compactMode);
  const selectedQuestionId = useCopilotStore((s) => s.selectedQuestionId);
  const streamingTextByQuestion = useCopilotStore((s) => s.streamingTextByQuestion);
  const wsConnected = useCopilotStore((s) => s.wsConnected);
  const settings = useCopilotStore((s) => s.settings);
  const audioStatus = useCopilotStore((s) => s.audioStatus);
  const micCapturing = useCopilotStore((s) => s.micCapturing);
  const micTranscribing = useCopilotStore((s) => s.micTranscribing);
  const generatingQuestion = useCopilotStore((s) => s.generatingQuestion);
  const speakingQuestionId = useCopilotStore((s) => s.speakingQuestionId);
  const aiVoiceAudioB64 = useCopilotStore((s) => s.aiVoiceAudioB64);
  const pendingAutoPlayQuestionId = useCopilotStore((s) => s.pendingAutoPlayQuestionId);
  const prepBrief = useCopilotStore((s) => s.prepBrief);
  const composerDraft = useCopilotStore((s) => s.composerDraft);
  const documents = useCopilotStore((s) => s.documents);
  const profiles = useCopilotStore((s) => s.profiles);

  const setSelectedQuestionId = useCopilotStore((s) => s.setSelectedQuestionId);
  const setComposerDraft = useCopilotStore((s) => s.setComposerDraft);
  const setMicCapturing = useCopilotStore((s) => s.setMicCapturing);
  const setMicTranscribing = useCopilotStore((s) => s.setMicTranscribing);
  const setSpeakingQuestionId = useCopilotStore((s) => s.setSpeakingQuestionId);
  const clearPendingAutoPlay = useCopilotStore((s) => s.clearPendingAutoPlay);
  const setConsentModalOpen = useCopilotStore((s) => s.setConsentModalOpen);
  const setAudioError = useCopilotStore((s) => s.setAudioError);
  const clearError = useCopilotStore((s) => s.clearError);
  const sendWsCommand = useCopilotStore((s) => s.sendWsCommand);
  const pauseActiveSession = useCopilotStore((s) => s.pauseActiveSession);
  const resumeActiveSession = useCopilotStore((s) => s.resumeActiveSession);
  const stopActiveSession = useCopilotStore((s) => s.stopActiveSession);
  const prepareMockInterview = useCopilotStore((s) => s.prepareMockInterview);
  const nextMockQuestion = useCopilotStore((s) => s.nextMockQuestion);
  const evaluateMockAnswer = useCopilotStore((s) => s.evaluateMockAnswer);
  const speakText = useCopilotStore((s) => s.speakText);
  const askManualQuestion = useCopilotStore((s) => s.askManualQuestion);
  const addNote = useCopilotStore((s) => s.addNote);
  const removeNote = useCopilotStore((s) => s.removeNote);
  const runAnalytics = useCopilotStore((s) => s.runAnalytics);
  const refreshSettingsAndUsage = useCopilotStore((s) => s.refreshSettingsAndUsage);
  const setActiveTab = useCopilotStore((s) => s.setActiveTab);
  const plannedQuestionCount = useCopilotStore((s) => s.plannedQuestionCount);
  const setPlannedQuestionCount = useCopilotStore((s) => s.setPlannedQuestionCount);
  const selectedDifficulty = useCopilotStore((s) => s.selectedDifficulty);
  const setSelectedDifficulty = useCopilotStore((s) => s.setSelectedDifficulty);

  const [focusMode, setFocusMode] = useState<'auto' | 'technical' | 'coding' | 'system_design' | 'hr'>(
    'auto'
  );
  const [countDraft, setCountDraft] = useState(String(plannedQuestionCount));
  const [showNotes, setShowNotes] = useState(false);
  const [noteInput, setNoteInput] = useState('');
  const [sending, setSending] = useState(false);

  useEffect(() => {
    setCountDraft(String(plannedQuestionCount));
  }, [plannedQuestionCount]);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const bufferSourceRef = useRef<AudioBufferSourceNode | null>(null);

  const revokeAudioUrl = () => {
    if (audioUrlRef.current && typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
  };

  const stopVoicePlayback = () => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    if (bufferSourceRef.current) {
      try {
        bufferSourceRef.current.stop();
      } catch {
        // ignore if already stopped
      }
      bufferSourceRef.current = null;
    }
    revokeAudioUrl();
    setSpeakingQuestionId(null);
  };

  useEffect(() => {
    return () => {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
      if (bufferSourceRef.current) {
        try {
          bufferSourceRef.current.stop();
        } catch {
          // ignore
        }
        bufferSourceRef.current = null;
      }
      revokeAudioUrl();
    };
  }, []);

  const playAudioBase64 = (questionId: string, b64: string) => {
    stopVoicePlayback();
    if (!b64 || typeof window === 'undefined') return;

    const raw = window.atob(b64);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) {
      bytes[i] = raw.charCodeAt(i);
    }

    const playWithWebAudio = async () => {
      const Ctx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!Ctx) return false;
      const ctx = audioCtxRef.current || new Ctx();
      audioCtxRef.current = ctx;
      if (ctx.state === 'suspended') {
        await ctx.resume();
      }
      const decoded = await ctx.decodeAudioData(bytes.buffer.slice(0));
      const src = ctx.createBufferSource();
      src.buffer = decoded;
      src.connect(ctx.destination);
      bufferSourceRef.current = src;
      src.onended = () => {
        if (bufferSourceRef.current === src) {
          bufferSourceRef.current = null;
        }
        setSpeakingQuestionId(null);
      };
      src.start(0);
      return true;
    };

    if (typeof Audio !== 'undefined' && typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function') {
      const blob = new Blob([bytes], { type: 'audio/mpeg' });
      const blobUrl = URL.createObjectURL(blob);
      audioUrlRef.current = blobUrl;
      const player = new Audio(blobUrl);
      audioRef.current = player;
      setSpeakingQuestionId(questionId);
      player.onended = () => {
        revokeAudioUrl();
        setSpeakingQuestionId(null);
      };
      player.onerror = () => {
        revokeAudioUrl();
        void playWithWebAudio().then((ok) => {
          if (!ok) {
            setSpeakingQuestionId(null);
            setAudioError({
              source: 'pipeline',
              code: 'TTS_PLAYBACK_FAILED',
              message: 'Could not play OpenAI TTS audio in Desktop renderer.',
              recoverable: true,
            });
          }
        });
      };
      void player.play().catch((err) => {
        void playWithWebAudio()
          .then((ok) => {
            if (!ok) {
              setSpeakingQuestionId(null);
              setAudioError({
                source: 'pipeline',
                code: 'TTS_PLAYBACK_BLOCKED',
                message: `AI voice playback blocked: ${err instanceof Error ? err.message : String(err)}`,
                recoverable: true,
              });
            }
          })
          .catch(() => {
            setSpeakingQuestionId(null);
            setAudioError({
              source: 'pipeline',
              code: 'TTS_PLAYBACK_BLOCKED',
              message: `AI voice playback failed: ${err instanceof Error ? err.message : String(err)}`,
              recoverable: true,
            });
          });
      });
      return;
    }

    setSpeakingQuestionId(questionId);
    void playWithWebAudio().catch(() => setSpeakingQuestionId(null));
  };

  if (!activeSession) {
    return (
      <div className="scroll-area">
        <div className="card stack-md">
          <h3 className="card-title">No Active Mock Practice Session</h3>
          <p className="muted" style={{ margin: 0 }}>
            Start a Mock Interview session from the Dashboard or reopen a saved session from History.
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
    questions.find((q) => q.status === 'classified') ||
    questions[questions.length - 1] ||
    null;

  const activeAnswer = activeQuestion
    ? [...activeSession.answers]
        .reverse()
        .find((a) => a.question_id === activeQuestion.id) || null
    : null;

  const autoSpeakEnabled = settings?.auto_speak_questions ?? true;
  const voiceName = settings?.openai_tts_voice || 'coral';
  const micStatus = audioStatus.microphone;

  useEffect(() => {
    if (!pendingAutoPlayQuestionId) return;
    const b64 = aiVoiceAudioB64[pendingAutoPlayQuestionId];
    if (b64 && autoSpeakEnabled) {
      playAudioBase64(pendingAutoPlayQuestionId, b64);
    }
    clearPendingAutoPlay();
  }, [pendingAutoPlayQuestionId, aiVoiceAudioB64, autoSpeakEnabled]);

  const handlePreparePlanFromDocs = async (overrideDifficulty?: QuestionDifficulty) => {
    if (activeSession.status !== 'active') {
      await resumeActiveSession();
    }
    clearError();
    stopVoicePlayback();
    await prepareMockInterview({
      count: plannedQuestionCount,
      difficulty: overrideDifficulty ?? selectedDifficulty,
      speak_first: autoSpeakEnabled,
      voice: voiceName,
    });
  };

  const handleNextQuestion = async (
    parentQuestionId?: string,
    targetQuestionId?: string,
    regenerate = false,
    overrideDifficulty?: QuestionDifficulty
  ) => {
    if (activeSession.status !== 'active') {
      await resumeActiveSession();
    }
    clearError();
    stopVoicePlayback();
    const res = await nextMockQuestion({
      focus: focusMode,
      difficulty: overrideDifficulty ?? selectedDifficulty,
      parent_question_id: parentQuestionId,
      question_id: targetQuestionId,
      regenerate,
      speak: autoSpeakEnabled,
      voice: voiceName,
    });
    if (res.audio_b64 && autoSpeakEnabled) {
      playAudioBase64(res.question.id, res.audio_b64);
    }
  };

  const handleSelectDifficulty = async (difficulty: QuestionDifficulty) => {
    setSelectedDifficulty(difficulty);
    if (!generatingQuestion && questions.length > 0) {
      await handleNextQuestion(undefined, undefined, false, difficulty);
    }
  };

  const handleReplayQuestionVoice = async (questionId: string, text: string) => {
    if (speakingQuestionId === questionId) {
      stopVoicePlayback();
      return;
    }
    const cached = aiVoiceAudioB64[questionId];
    if (cached) {
      playAudioBase64(questionId, cached);
      return;
    }
    const b64 = await speakText(questionId, text);
    if (b64) {
      playAudioBase64(questionId, b64);
    }
  };

  const handleSpeakArbitrary = async (questionId: string, text: string) => {
    const b64 = await speakText(questionId, text);
    if (b64) {
      playAudioBase64(questionId, b64);
    }
  };

  const toggleMic = async (gradeImmediately: boolean) => {
    clearError();
    if (micCapturing) {
      await window.copilotAPI?.audio.stopCapture('microphone');
      setMicCapturing(false);
      setMicTranscribing(!gradeImmediately);
      await new Promise((r) => setTimeout(r, 80));
      sendWsCommand('audio.control', {
        action: 'stop',
        source: 'microphone',
        auto_generate_answer: gradeImmediately,
        evaluate_question_id: gradeImmediately && activeQuestion ? activeQuestion.id : undefined,
      });
      if (!gradeImmediately) {
        setTimeout(() => setMicTranscribing(false), 6000);
      }
      return;
    }

    stopVoicePlayback();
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
        source: 'microphone',
        code: 'ELECTRON_IPC_UNAVAILABLE',
        message: 'Native microphone capture requires running inside the Electron desktop app.',
        recoverable: true,
      });
      return;
    }

    const res = await window.copilotAPI.audio.startCapture('microphone', settings?.mic_device_id);
    if (res.started) {
      setMicTranscribing(false);
      setMicCapturing(true);
    }
  };

  const toggleAutoSpeak = async () => {
    await api.updateSettings({ auto_speak_questions: !autoSpeakEnabled });
    await refreshSettingsAndUsage();
  };

  const handleSubmitDraft = async () => {
    if (micCapturing) {
      await toggleMic(true);
      return;
    }
    const text = composerDraft.trim();
    if (!text) return;
    setSending(true);
    try {
      setComposerDraft('');
      if (activeQuestion) {
        await evaluateMockAnswer({
          question_id: activeQuestion.id,
          answer_text: text,
          source: 'manual',
          record_transcript: true,
        });
      } else {
        await askManualQuestion({ question_text: text });
      }
    } finally {
      setSending(false);
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!noteInput.trim()) return;
    await addNote(noteInput.trim(), 'mock-practice', activeQuestion?.id);
    setNoteInput('');
  };

  return (
    <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      {/* Clean Top Mock Interview Bar */}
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
          <select
            className="select"
            style={{ width: 135, padding: '4px 8px', fontSize: 11.5 }}
            value={focusMode}
            onChange={(e) => setFocusMode(e.target.value as typeof focusMode)}
            title="Mock Question Focus"
          >
            <option value="auto">Auto (JD + CV Mix)</option>
            <option value="technical">Technical / RAG</option>
            <option value="system_design">System Design</option>
            <option value="coding">Coding / SQL</option>
            <option value="hr">Behavioral (STAR)</option>
          </select>

          <div className="row" style={{ gap: 4 }}>
            <input
              type="number"
              min={1}
              max={30}
              aria-label="Number of questions"
              className="input"
              style={{ width: 52, padding: '3px 6px', fontSize: 11.5, textAlign: 'center' }}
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
              title="Number of questions to prepare (1–30)"
            />
            <button
              type="button"
              className="btn btn-sm"
              disabled={generatingQuestion}
              onClick={() => void handlePreparePlanFromDocs()}
              title={`Analyze Resume, JD & Uploaded Docs and prepare ${plannedQuestionCount} ${selectedDifficulty} question(s)`}
            >
              <BookOpen size={12} />
              Prepare Plan ({plannedQuestionCount} Qs)
            </button>
          </div>

          <div className="row" style={{ gap: 3 }} role="group" aria-label="Question difficulty">
            {DIFFICULTY_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                className={`btn btn-sm ${selectedDifficulty === opt.value ? 'btn-primary' : ''}`}
                style={{ padding: '4px 8px', fontSize: 11 }}
                disabled={generatingQuestion}
                title={opt.title}
                onClick={() => void handleSelectDifficulty(opt.value)}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            className="btn btn-sm btn-primary"
            disabled={generatingQuestion}
            onClick={() => void handleNextQuestion()}
            title="Advance to next prepared Resume/JD question (or generate a new one) and speak aloud"
          >
            <Sparkles size={13} />
            {generatingQuestion ? 'Preparing...' : 'Next Mock Question'}
          </button>

          <button
            type="button"
            className={`btn btn-sm ${autoSpeakEnabled ? 'pill-emerald' : ''}`}
            onClick={() => void toggleAutoSpeak()}
            title={`AI Interviewer voice (${voiceName})`}
          >
            {autoSpeakEnabled ? <Volume2 size={13} /> : <VolumeX size={13} />}
            Voice ({voiceName}): {autoSpeakEnabled ? 'ON' : 'OFF'}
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
            Report
          </button>
        </div>
      </div>

      {/* Main 2-Pane AI Voice Mock Interview Room */}
      <div className={`interview-split ${compactMode ? 'compact' : ''}`}>
        {/* Left Column: AI Interviewer Prompt + Spoken Candidate Transcript + Mic Composer */}
        <div className="pane">
          <div className="pane-head">
            <strong style={{ fontSize: 12 }}>
              AI Interviewer &amp; Your Spoken Turns ({questions.length})
            </strong>
            <span className="pill">
              <BookOpen size={11} /> {documents.length} Docs · {profiles.length} Profiles
            </span>
          </div>

          <div className="pane-body stack-sm">
            {prepBrief && (
              <div
                className="card stack-sm"
                style={{
                  padding: '8px 10px',
                  borderColor: 'rgba(129, 140, 248, 0.35)',
                  background: 'rgba(99, 102, 241, 0.08)',
                }}
              >
                <div className="row-between" style={{ flexWrap: 'wrap' }}>
                  <strong style={{ fontSize: 11.5, color: 'var(--accent-indigo)' }}>
                    AI Dossier Plan (Extracted from Resume, JD &amp; Portfolio)
                  </strong>
                </div>
                {prepBrief.prep_summary && (
                  <div className="muted" style={{ fontSize: 11.5 }}>
                    {prepBrief.prep_summary}
                  </div>
                )}
                {(prepBrief.jd_focus_areas?.length > 0 || prepBrief.candidate_skills?.length > 0) && (
                  <div className="row" style={{ flexWrap: 'wrap', gap: 4 }}>
                    {prepBrief.jd_focus_areas?.slice(0, 4).map((tag) => (
                      <span key={tag} className="pill pill-indigo" style={{ fontSize: 10 }}>
                        JD: {tag}
                      </span>
                    ))}
                    {prepBrief.candidate_skills?.slice(0, 4).map((tag) => (
                      <span key={tag} className="pill" style={{ fontSize: 10 }}>
                        CV: {tag}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}

            {questions.length > 0 && (
              <div className="row" style={{ flexWrap: 'wrap', gap: 5 }}>
                {questions.map((q, idx) => {
                  const isActive = q.id === activeQuestion?.id;
                  const statusTone =
                    isActive
                      ? 'btn-primary'
                      : q.status === 'answered'
                        ? 'pill-emerald'
                        : '';
                  const qDiff = resolveQuestionDifficulty(q);
                  const diffLabel = formatDifficultyLabel(qDiff);
                  return (
                    <button
                      key={q.id}
                      type="button"
                      className={`btn btn-sm ${statusTone}`}
                      style={{ padding: '3px 8px', fontSize: 11 }}
                      onClick={() => void handleNextQuestion(undefined, q.id)}
                      title={`${diffLabel}: ${q.question_text}`}
                    >
                      Q{idx + 1} · {q.category === 'system_design' ? 'SD' : q.category.toUpperCase()} · {diffLabel}
                      {q.status === 'prepared' ? ' (Queued)' : q.status === 'answered' ? ' ✓' : ''}
                    </button>
                  );
                })}
              </div>
            )}

            {activeQuestion ? (
              <div
                className="card stack-sm"
                style={{
                  borderColor: 'var(--accent-cyan)',
                  background: 'rgba(56, 189, 248, 0.08)',
                }}
              >
                <div className="row-between" style={{ flexWrap: 'wrap' }}>
                  <div className="row">
                    <span className="pill pill-cyan">AI Interviewer ({voiceName})</span>
                    <span className="pill pill-indigo">
                      {activeQuestion.category.replace('_', ' ').toUpperCase()}
                    </span>
                    <span
                      className={`pill ${difficultyBadgeClass(resolveQuestionDifficulty(activeQuestion))}`}
                    >
                      {formatDifficultyLabel(resolveQuestionDifficulty(activeQuestion))}
                    </span>
                    {activeQuestion.is_follow_up && <span className="pill pill-amber">Follow-up</span>}
                  </div>
                  <button
                    type="button"
                    className={`btn btn-sm ${speakingQuestionId === activeQuestion.id ? 'btn-danger' : ''}`}
                    onClick={() =>
                      void handleReplayQuestionVoice(activeQuestion.id, activeQuestion.question_text)
                    }
                  >
                    {speakingQuestionId === activeQuestion.id ? (
                      <>
                        <Square size={11} /> Stop Voice
                      </>
                    ) : (
                      <>
                        <Volume2 size={12} /> Speak Question
                      </>
                    )}
                  </button>
                </div>
                <div style={{ fontSize: 13.5, fontWeight: 600, lineHeight: 1.5 }}>
                  {activeQuestion.question_text}
                </div>
                {activeQuestion.context_summary && (
                  <div className="muted" style={{ fontSize: 11.5 }}>
                    {activeQuestion.context_summary
                      .replace(/\[Difficulty:\s*[^\]]+\]\s*/i, '')
                      .trim()}
                  </div>
                )}
              </div>
            ) : (
              <div className="card stack-sm" style={{ padding: 14 }}>
                <strong>No Interview Plan Generated Yet</strong>
                <div className="muted">
                  Set your question count ({plannedQuestionCount}) and difficulty (Default, Easy,
                  Medium, or Difficult) above, then click{' '}
                  <strong>Prepare Plan ({plannedQuestionCount} Qs)</strong> — the AI will analyze
                  your Resume, Job Description, and {documents.length} Document(s) / {profiles.length}{' '}
                  Project(s) and ask Question 1 aloud.
                </div>
                <div className="row" style={{ flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    disabled={generatingQuestion}
                    onClick={() => void handlePreparePlanFromDocs()}
                  >
                    <Sparkles size={13} />
                    {generatingQuestion ? 'Analyzing Resume & JD...' : 'Prepare & Start AI Interview'}
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => setActiveTab('knowledge')}
                  >
                    Upload Resume / JD
                  </button>
                </div>
              </div>
            )}

            {activeSession.transcripts.map((t) => {
              const linkedQ = questions.find((q) => q.transcript_id === t.id);
              const isCandidate = t.speaker_label === 'candidate';
              return (
                <div
                  key={t.id}
                  style={{
                    padding: '8px 10px',
                    borderRadius: 9,
                    background: isCandidate
                      ? 'rgba(52, 211, 153, 0.08)'
                      : 'rgba(56, 189, 248, 0.06)',
                    border: '1px solid var(--border-subtle)',
                  }}
                >
                  <div className="row-between" style={{ marginBottom: 3 }}>
                    <span className={`pill ${isCandidate ? 'pill-emerald' : 'pill-cyan'}`}>
                      {isCandidate ? 'Your Answer' : t.speaker_label}
                    </span>
                    {!isCandidate && linkedQ && (
                      <button
                        type="button"
                        className="btn btn-sm"
                        style={{ padding: '2px 7px', fontSize: 10.5 }}
                        onClick={() => setSelectedQuestionId(linkedQ.id)}
                      >
                        View Score
                      </button>
                    )}
                  </div>
                  <div style={{ fontSize: 12.5 }}>{t.text}</div>
                </div>
              );
            })}
          </div>

          {/* Voice + Text Answer Composer Dock */}
          <div className="composer-dock">
            <textarea
              className="textarea"
              style={{ minHeight: 58, maxHeight: 130 }}
              placeholder={
                micCapturing
                  ? `Listening (${micStatus.rms_db.toFixed(0)} dBFS)... Speak your answer, then click Stop & Grade.`
                  : micTranscribing
                    ? 'Transcribing your spoken answer...'
                    : activeQuestion
                      ? 'Click Speak Answer (Mic), or type/edit your answer to grade accuracy...'
                      : 'Click "Prepare Plan" or "Next Mock Question" above, or type a custom question to practice...'
              }
              value={composerDraft}
              onChange={(e) => setComposerDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  void handleSubmitDraft();
                }
              }}
            />

            <div className="row-between" style={{ flexWrap: 'wrap', gap: 6 }}>
              <div className="row">
                <button
                  type="button"
                  className={`btn btn-sm ${micCapturing ? 'btn-danger' : ''}`}
                  onClick={() => void toggleMic(false)}
                  title={
                    micCapturing
                      ? 'Stop mic and place transcript in box to edit before grading'
                      : 'Record your spoken answer via microphone (RAM only)'
                  }
                >
                  {micCapturing ? <MicOff size={13} /> : <Mic size={13} />}
                  {micCapturing ? `Stop & Edit (${micStatus.rms_db.toFixed(0)} dB)` : 'Speak Answer'}
                </button>

                {micCapturing && activeQuestion && (
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => void toggleMic(true)}
                  >
                    <Check size={13} /> Stop &amp; Grade Answer
                  </button>
                )}
              </div>

              {!micCapturing && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  disabled={sending || !composerDraft.trim()}
                  onClick={() => void handleSubmitDraft()}
                >
                  <Send size={13} />
                  {activeQuestion ? 'Grade Answer' : 'Practice Custom Question'}
                </button>
              )}
            </div>
          </div>
        </div>

        {/* Right Column: Instant Accuracy Rating, Rubric & Ideal Principal-Architect Answer */}
        <div className="pane">
          <div className="pane-head" style={{ flexWrap: 'wrap' }}>
            <div className="row" style={{ overflowX: 'auto', maxWidth: '100%' }}>
              {questions.length === 0 ? (
                <strong style={{ fontSize: 12 }}>Accuracy Rating &amp; Coach Feedback</strong>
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
                    {q.question_text.slice(0, 24)}
                    {q.question_text.length > 24 ? '...' : ''}
                  </button>
                ))
              )}
            </div>
          </div>

          <div className="pane-body stack-md">
            {showNotes && (
              <div className="card stack-sm" style={{ borderColor: 'var(--border-active)' }}>
                <div className="row-between">
                  <strong style={{ fontSize: 12 }}>Practice Session Notes</strong>
                  <button type="button" className="btn btn-sm" onClick={() => setShowNotes(false)}>
                    Close
                  </button>
                </div>
                <form onSubmit={(e) => void handleAddNote(e)} className="row">
                  <input
                    className="input"
                    placeholder="Add a reminder or gap note..."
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
              onFollowUpProbe={(qid) => void handleNextQuestion(qid)}
              onNextQuestion={() => void handleNextQuestion()}
              onSpeakText={(qid, text) => void handleSpeakArbitrary(qid, text)}
            />
          </div>
        </div>
      </div>
    </div>
  );
}

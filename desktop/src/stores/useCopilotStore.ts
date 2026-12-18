import { create } from 'zustand';
import { api } from '../services/api';
import type {
  AnalyticsReport,
  AnswerSuggestionItem,
  AppSettings,
  AudioDeviceInfo,
  AudioErrorPayload,
  AudioStatusPayload,
  DatabaseStats,
  HealthResponse,
  InterviewNoteItem,
  KnowledgeDocument,
  MacPermissionStatus,
  MockPrepareResponse,
  MockQuestionResponse,
  NavTab,
  PrepBrief,
  ProjectProfile,
  QuestionDifficulty,
  QuestionDifficultyLevel,
  QuestionItem,
  ServerWSEvent,
  SessionDetail,
  SessionSummary,
  SessionType,
  TranscriptItem,
  UsageSummary,
} from '../types';

interface PartialTranscriptMap {
  microphone?: string;
  system_audio?: string;
}

interface CopilotState {
  activeTab: NavTab;
  workspaceSubTab: 'all' | 'answers' | 'coding' | 'system_design' | 'hr';
  compactMode: boolean;
  alwaysOnTop: boolean;
  opacity: number;
  wsConnected: boolean;

  health: HealthResponse | null;
  settings: AppSettings | null;
  usage: UsageSummary | null;
  dbStats: DatabaseStats | null;
  permissions: MacPermissionStatus | null;
  audioDevices: AudioDeviceInfo[];
  micCapturing: boolean;
  sysCapturing: boolean;
  micTranscribing: boolean;
  generatingQuestion: boolean;
  speakingQuestionId: string | null;
  aiVoiceAudioB64: Record<string, string>;
  composerDraft: string;
  wsSender: ((type: string, payload?: Record<string, unknown>) => boolean) | null;

  sessions: SessionSummary[];
  activeSession: SessionDetail | null;
  partialTranscripts: PartialTranscriptMap;
  selectedQuestionId: string | null;
  streamingTextByQuestion: Record<string, string>;
  audioStatus: Record<'microphone' | 'system_audio', AudioStatusPayload>;
  audioError: AudioErrorPayload | null;
  bannerError: string | null;
  consentModalOpen: boolean;

  documents: KnowledgeDocument[];
  profiles: ProjectProfile[];
  prepBrief: PrepBrief | null;
  pendingAutoPlayQuestionId: string | null;
  plannedQuestionCount: number;
  selectedDifficulty: QuestionDifficulty;
  analytics: AnalyticsReport | null;

  setActiveTab: (tab: NavTab) => void;
  setWorkspaceSubTab: (sub: CopilotState['workspaceSubTab']) => void;
  setSelectedQuestionId: (id: string | null) => void;
  setPlannedQuestionCount: (count: number) => void;
  setSelectedDifficulty: (difficulty: QuestionDifficulty) => void;
  setWsConnected: (connected: boolean) => void;
  setConsentModalOpen: (open: boolean) => void;
  clearError: () => void;
  setAudioError: (err: AudioErrorPayload | null) => void;
  setWindowFlags: (flags: { compactMode?: boolean; alwaysOnTop?: boolean; opacity?: number }) => void;

  bootstrap: () => Promise<void>;
  refreshHealth: () => Promise<void>;
  refreshSessions: () => Promise<void>;
  refreshKnowledge: () => Promise<void>;
  refreshSettingsAndUsage: () => Promise<void>;
  refreshAudioSystem: () => Promise<void>;

  startSession: (payload: {
    title: string;
    role_title?: string;
    company?: string;
    session_type: SessionType;
    audio_consent_granted: boolean;
  }) => Promise<SessionDetail>;
  openSession: (sessionId: string) => Promise<void>;
  pauseActiveSession: () => Promise<void>;
  resumeActiveSession: () => Promise<void>;
  stopActiveSession: () => Promise<void>;
  deleteSessionById: (sessionId: string) => Promise<void>;

  askManualQuestion: (payload: {
    question_text: string;
    category_override?: 'hr' | 'technical' | 'coding' | 'system_design';
    parent_question_id?: string;
    coding_language?: 'python' | 'sql' | 'algorithms' | 'debugging';
  }) => Promise<void>;
  addNote: (content: string, tag?: string, questionId?: string) => Promise<void>;
  removeNote: (noteId: string) => Promise<void>;
  runAnalytics: (sessionId: string) => Promise<AnalyticsReport>;

  prepareMockInterview: (payload?: {
    count?: number;
    difficulty?: QuestionDifficulty;
    job_description_text?: string;
    speak_first?: boolean;
    voice?: string;
  }) => Promise<MockPrepareResponse>;
  nextMockQuestion: (payload?: {
    focus?: 'auto' | 'technical' | 'coding' | 'system_design' | 'hr';
    difficulty?: QuestionDifficulty;
    parent_question_id?: string;
    question_id?: string;
    regenerate?: boolean;
    speak?: boolean;
    voice?: string;
  }) => Promise<MockQuestionResponse>;
  clearPendingAutoPlay: () => void;
  evaluateMockAnswer: (payload: {
    question_id: string;
    answer_text: string;
    source?: 'microphone' | 'manual';
    record_transcript?: boolean;
  }) => Promise<void>;
  speakText: (questionId: string, text: string) => Promise<string | null>;
  setSpeakingQuestionId: (id: string | null) => void;
  triggerAnswerForQuestion: (questionId: string) => Promise<void>;
  setComposerDraft: (text: string) => void;
  setMicTranscribing: (flag: boolean) => void;
  setWsSender: (fn: ((type: string, payload?: Record<string, unknown>) => boolean) | null) => void;
  sendWsCommand: (type: string, payload?: Record<string, unknown>) => boolean;
  setMicCapturing: (flag: boolean) => void;
  setSysCapturing: (flag: boolean) => void;
  handleWSEvent: (ev: ServerWSEvent) => void;
}

const defaultAudioStatus = (source: 'microphone' | 'system_audio'): AudioStatusPayload => ({
  source,
  active: false,
  device_name: null,
  rms_db: -96,
  peak_db: -96,
  clipping: false,
  buffer_fill_pct: 0,
  echo_suppressed_frames: 0,
  sample_rate: 16000,
  health: 'inactive',
});

export const useCopilotStore = create<CopilotState>((set, get) => ({
  activeTab: 'dashboard',
  workspaceSubTab: 'all',
  compactMode: false,
  alwaysOnTop: false,
  opacity: 1.0,
  wsConnected: false,

  health: null,
  settings: null,
  usage: null,
  dbStats: null,
  permissions: null,
  audioDevices: [],
  micCapturing: false,
  sysCapturing: false,
  micTranscribing: false,
  generatingQuestion: false,
  speakingQuestionId: null,
  aiVoiceAudioB64: {},
  composerDraft: '',
  wsSender: null,

  sessions: [],
  activeSession: null,
  partialTranscripts: {},
  selectedQuestionId: null,
  streamingTextByQuestion: {},
  audioStatus: {
    microphone: defaultAudioStatus('microphone'),
    system_audio: defaultAudioStatus('system_audio'),
  },
  audioError: null,
  bannerError: null,
  consentModalOpen: false,

  documents: [],
  profiles: [],
  prepBrief: null,
  pendingAutoPlayQuestionId: null,
  plannedQuestionCount: 6,
  selectedDifficulty: 'default',
  analytics: null,

  setActiveTab: (activeTab) => set({ activeTab }),
  setWorkspaceSubTab: (workspaceSubTab) => set({ workspaceSubTab }),
  setSelectedQuestionId: (selectedQuestionId) => set({ selectedQuestionId }),
  setPlannedQuestionCount: (count) =>
    set({ plannedQuestionCount: Math.max(1, Math.min(30, Math.round(count) || 1)) }),
  setSelectedDifficulty: (selectedDifficulty) => set({ selectedDifficulty }),
  setWsConnected: (wsConnected) => set({ wsConnected }),
  setConsentModalOpen: (consentModalOpen) => set({ consentModalOpen }),
  clearError: () => set({ bannerError: null, audioError: null }),
  setAudioError: (audioError) => set({ audioError }),
  setWindowFlags: (flags) => set((state) => ({ ...state, ...flags })),

  setComposerDraft: (composerDraft) => set({ composerDraft }),
  setMicTranscribing: (micTranscribing) => set({ micTranscribing }),
  setWsSender: (wsSender) => set({ wsSender }),
  sendWsCommand: (type, payload = {}) => {
    const fn = get().wsSender;
    return fn ? fn(type, payload) : false;
  },
  setMicCapturing: (micCapturing) => set({ micCapturing }),
  setSysCapturing: (sysCapturing) => set({ sysCapturing }),
  setSpeakingQuestionId: (speakingQuestionId) => set({ speakingQuestionId }),
  clearPendingAutoPlay: () => set({ pendingAutoPlayQuestionId: null }),

  bootstrap: async () => {
    await Promise.allSettled([
      get().refreshHealth(),
      get().refreshSessions(),
      get().refreshKnowledge(),
      get().refreshSettingsAndUsage(),
      get().refreshAudioSystem(),
    ]);
    if (window.copilotAPI?.window) {
      const ws = await window.copilotAPI.window.getState();
      set({
        alwaysOnTop: ws.alwaysOnTop,
        opacity: ws.opacity,
        compactMode: ws.compactMode,
      });
    }
  },

  refreshHealth: async () => {
    try {
      const health = await api.health();
      set({ health, bannerError: null });
    } catch (err) {
      set({
        health: null,
        bannerError: `Backend unreachable on 127.0.0.1:8765 (${err instanceof Error ? err.message : String(err)})`,
      });
    }
  },

  refreshSessions: async () => {
    try {
      const sessions = await api.listSessions();
      set({ sessions });
    } catch {
      // handled by health
    }
  },

  refreshKnowledge: async () => {
    try {
      const [documents, profiles] = await Promise.all([api.listDocuments(), api.listProfiles()]);
      set({ documents, profiles });
    } catch {
      // ignore if backend down
    }
  },

  refreshSettingsAndUsage: async () => {
    try {
      const [settings, usage, dbStats] = await Promise.all([
        api.getSettings(),
        api.getUsage(),
        api.getDatabaseStats(),
      ]);
      set({ settings, usage, dbStats });
    } catch {
      // ignore
    }
  },

  refreshAudioSystem: async () => {
    if (!window.copilotAPI?.audio) return;
    try {
      const [permissions, audioDevices] = await Promise.all([
        window.copilotAPI.audio.getPermissions(),
        window.copilotAPI.audio.listDevices(),
      ]);
      set({ permissions, audioDevices });
    } catch {
      // ignore
    }
  },

  startSession: async (payload) => {
    const { settings } = get();
    const created = await api.createSession({
      ...payload,
      mic_device: settings?.mic_device_id ?? null,
      system_audio_device: settings?.system_audio_device_id ?? null,
    });
    const detail = await api.getSession(created.id);
    const hasReport = typeof detail.analytics_json?.completeness_score === 'number';
    set({
      activeSession: detail,
      selectedQuestionId: null,
      partialTranscripts: {},
      streamingTextByQuestion: {},
      prepBrief: detail.analytics_json?.prep_brief ?? null,
      pendingAutoPlayQuestionId: null,
      analytics: hasReport ? (detail.analytics_json as AnalyticsReport) : null,
      activeTab: 'interview',
    });
    await get().refreshSessions();
    return detail;
  },

  openSession: async (sessionId) => {
    const detail = await api.getSession(sessionId);
    const firstActiveOrLast =
      detail.questions.find((q) => q.status === 'classified')?.id ??
      detail.questions[detail.questions.length - 1]?.id ??
      null;
    const hasReport = typeof detail.analytics_json?.completeness_score === 'number';
    set({
      activeSession: detail,
      selectedQuestionId: firstActiveOrLast,
      partialTranscripts: {},
      streamingTextByQuestion: {},
      prepBrief: detail.analytics_json?.prep_brief ?? null,
      pendingAutoPlayQuestionId: null,
      analytics: hasReport ? (detail.analytics_json as AnalyticsReport) : null,
    });
  },

  pauseActiveSession: async () => {
    const cur = get().activeSession;
    if (!cur) return;
    const updated = await api.pauseSession(cur.id);
    set({ activeSession: { ...cur, ...updated } });
    await get().refreshSessions();
  },

  resumeActiveSession: async () => {
    const cur = get().activeSession;
    if (!cur) return;
    const updated = await api.resumeSession(cur.id);
    set({ activeSession: { ...cur, ...updated } });
    await get().refreshSessions();
  },

  stopActiveSession: async () => {
    const cur = get().activeSession;
    if (!cur) return;
    if (window.copilotAPI?.audio) {
      await window.copilotAPI.audio.stopCapture();
    }
    set({ micCapturing: false, sysCapturing: false });
    const updated = await api.stopSession(cur.id);
    const detail = await api.getSession(cur.id);
    set({ activeSession: { ...detail, ...updated } });
    await get().refreshSessions();
  },

  deleteSessionById: async (sessionId) => {
    await api.deleteSession(sessionId);
    const active = get().activeSession;
    if (active?.id === sessionId) {
      set({ activeSession: null, selectedQuestionId: null, analytics: null });
    }
    await get().refreshSessions();
  },

  askManualQuestion: async (payload) => {
    const cur = get().activeSession;
    if (!cur) throw new Error('Start or select a session first.');
    const q = await api.askQuestion(cur.id, payload);
    set({ selectedQuestionId: q.id });
  },

  prepareMockInterview: async (payload = {}) => {
    const cur = get().activeSession;
    if (!cur) throw new Error('Start or select a session first.');
    set({ generatingQuestion: true, bannerError: null });
    try {
      const res = await api.prepareMockInterview(cur.id, payload);
      const activeId = res.active_question?.id ?? res.questions[0]?.id ?? null;
      const refreshed = await api.getSession(cur.id);
      set((state) => ({
        activeSession: refreshed,
        selectedQuestionId: activeId,
        prepBrief: res.prep_brief || refreshed.analytics_json?.prep_brief || null,
        pendingAutoPlayQuestionId: res.audio_b64 && activeId ? activeId : null,
        aiVoiceAudioB64:
          res.audio_b64 && activeId
            ? { ...state.aiVoiceAudioB64, [activeId]: res.audio_b64 }
            : state.aiVoiceAudioB64,
        bannerError: res.tts_error ? `Voice notice: ${res.tts_error}` : state.bannerError,
      }));
      await get().refreshKnowledge();
      return res;
    } finally {
      set({ generatingQuestion: false });
    }
  },

  nextMockQuestion: async (payload = {}) => {
    const cur = get().activeSession;
    if (!cur) throw new Error('Start or select a session first.');
    set({ generatingQuestion: true, bannerError: null });
    try {
      const res = await api.nextMockQuestion(cur.id, payload);
      set((state) => ({
        selectedQuestionId: res.question.id,
        activeSession: state.activeSession
          ? {
              ...state.activeSession,
              questions: state.activeSession.questions.some((q) => q.id === res.question.id)
                ? state.activeSession.questions.map((q) =>
                    q.id === res.question.id ? res.question : q
                  )
                : [...state.activeSession.questions, res.question],
            }
          : state.activeSession,
        aiVoiceAudioB64: res.audio_b64
          ? { ...state.aiVoiceAudioB64, [res.question.id]: res.audio_b64 }
          : state.aiVoiceAudioB64,
        bannerError: res.tts_error ? `Voice notice: ${res.tts_error}` : state.bannerError,
      }));
      return res;
    } finally {
      set({ generatingQuestion: false });
    }
  },

  evaluateMockAnswer: async (payload) => {
    const cur = get().activeSession;
    if (!cur) throw new Error('Start or select a session first.');
    set({ selectedQuestionId: payload.question_id, bannerError: null });
    await api.evaluateMockAnswer(cur.id, payload);
  },

  speakText: async (questionId, text) => {
    const cur = get().activeSession;
    if (!cur) return null;
    const voice = get().settings?.openai_tts_voice || 'coral';
    const res = await api.speakText(cur.id, { text, voice });
    set((state) => ({
      aiVoiceAudioB64: { ...state.aiVoiceAudioB64, [questionId]: res.audio_b64 },
    }));
    return res.audio_b64;
  },

  triggerAnswerForQuestion: async (questionId) => {
    const cur = get().activeSession;
    if (!cur) return;
    set({ selectedQuestionId: questionId });
    await api.triggerQuestionAnswer(cur.id, questionId);
  },

  addNote: async (content, tag, questionId) => {
    const cur = get().activeSession;
    if (!cur) return;
    const note: InterviewNoteItem = await api.createNote(cur.id, {
      content,
      tag,
      question_id: questionId,
    });
    set((state) => {
      if (!state.activeSession || state.activeSession.id !== cur.id) return state;
      return {
        activeSession: {
          ...state.activeSession,
          notes: [...state.activeSession.notes, note],
        },
      };
    });
  },

  removeNote: async (noteId) => {
    const cur = get().activeSession;
    if (!cur) return;
    await api.deleteNote(cur.id, noteId);
    set((state) => {
      if (!state.activeSession || state.activeSession.id !== cur.id) return state;
      return {
        activeSession: {
          ...state.activeSession,
          notes: state.activeSession.notes.filter((n) => n.id !== noteId),
        },
      };
    });
  },

  runAnalytics: async (sessionId) => {
    const report = await api.analyzeSession(sessionId);
    set((state) => ({
      analytics: report,
      activeSession:
        state.activeSession && state.activeSession.id === sessionId
          ? {
              ...state.activeSession,
              summary: report.interview_summary,
              completeness_score: report.completeness_score,
              analytics_json: report,
            }
          : state.activeSession,
    }));
    await get().refreshSessions();
    return report;
  },

  handleWSEvent: (ev) => {
    const { type, session_id, payload } = ev;
    set((state) => {
      const cur = state.activeSession;
      if (type === 'audio.status') {
        const p = payload as unknown as AudioStatusPayload;
        return {
          audioStatus: {
            ...state.audioStatus,
            [p.source]: p,
          },
        };
      }
      if (type === 'audio.error') {
        return { audioError: payload as unknown as AudioErrorPayload };
      }

      if (!cur || cur.id !== session_id) return state;

      if (type === 'transcript.partial') {
        const src = (payload.source as 'microphone' | 'system_audio') || 'system_audio';
        return {
          partialTranscripts: {
            ...state.partialTranscripts,
            [src]: String(payload.text || ''),
          },
        };
      }

      if (type === 'transcript.final') {
        const item: TranscriptItem = {
          id: String(payload.transcript_id),
          session_id,
          source: payload.source as TranscriptItem['source'],
          speaker_label: String(payload.speaker_label || 'unknown'),
          text: String(payload.text || ''),
          is_final: true,
          start_ms: Number(payload.start_ms || 0),
          end_ms: Number(payload.end_ms || 0),
          confidence: (payload.confidence as number | null) ?? null,
          provider: String(payload.provider || 'openai'),
          model: String(payload.model || ''),
          created_at: ev.timestamp,
        };
        const exists = cur.transcripts.some((t) => t.id === item.id);
        const src = item.source === 'microphone' ? 'microphone' : 'system_audio';

        // If mic dictation arrived while user stopped mic without auto-send, put it in composerDraft
        let nextDraft = state.composerDraft;
        if (item.source === 'microphone' && item.text.trim() && state.micTranscribing) {
          nextDraft = state.composerDraft
            ? `${state.composerDraft.trim()} ${item.text.trim()}`
            : item.text.trim();
        }

        return {
          composerDraft: nextDraft,
          micTranscribing: item.source === 'microphone' ? false : state.micTranscribing,
          partialTranscripts: { ...state.partialTranscripts, [src]: undefined },
          activeSession: {
            ...cur,
            transcripts: exists ? cur.transcripts : [...cur.transcripts, item],
          },
        };
      }

      if (type === 'question.detected') {
        const qId = String(payload.question_id);
        if (cur.questions.some((q) => q.id === qId)) {
          return { selectedQuestionId: qId };
        }
        const newQ: QuestionItem = {
          id: qId,
          session_id,
          transcript_id: (payload.transcript_id as string | null) ?? null,
          question_text: String(payload.question_text || ''),
          category: 'technical',
          is_follow_up: Boolean(payload.is_follow_up),
          parent_question_id: (payload.parent_question_id as string | null) ?? null,
          context_summary: (payload.context_summary as string | null) ?? null,
          confidence: 0.8,
          status: 'detected',
          created_at: ev.timestamp,
        };
        return {
          selectedQuestionId: qId,
          activeSession: { ...cur, questions: [...cur.questions, newQ] },
        };
      }

      if (type === 'question.classified') {
        const qId = String(payload.question_id);
        return {
          activeSession: {
            ...cur,
            questions: cur.questions.map((q) =>
              q.id === qId
                ? {
                    ...q,
                    category: payload.category as QuestionItem['category'],
                    subcategory: (payload.subcategory as string | null) ?? null,
                    difficulty:
                      (payload.difficulty as QuestionDifficultyLevel | undefined) ?? q.difficulty,
                    confidence: Number(payload.confidence ?? q.confidence),
                    status: 'classified',
                  }
                : q
            ),
          },
        };
      }

      if (type === 'answer.started') {
        const qId = String(payload.question_id);
        const aId = String(payload.answer_id);
        const stub: AnswerSuggestionItem = {
          id: aId,
          session_id,
          question_id: qId,
          engine: payload.engine as AnswerSuggestionItem['engine'],
          model: String(payload.model || ''),
          direct_answer: '',
          full_markdown: '',
          confidence: 'medium',
          confidence_score: 0.5,
          status: 'streaming',
          latency_ms: 0,
          created_at: ev.timestamp,
        };
        return {
          selectedQuestionId: qId,
          streamingTextByQuestion: { ...state.streamingTextByQuestion, [qId]: '' },
          activeSession: {
            ...cur,
            answers: [...cur.answers.filter((a) => a.id !== aId), stub],
          },
        };
      }

      if (type === 'answer.delta') {
        const qId = String(payload.question_id);
        const acc =
          typeof payload.accumulated_text === 'string'
            ? payload.accumulated_text
            : `${state.streamingTextByQuestion[qId] || ''}${String(payload.delta || '')}`;
        return {
          streamingTextByQuestion: { ...state.streamingTextByQuestion, [qId]: acc },
        };
      }

      if (type === 'answer.completed') {
        const qId = String(payload.question_id);
        const aId = String(payload.answer_id);
        const completed: AnswerSuggestionItem = {
          id: aId,
          session_id,
          question_id: qId,
          engine: payload.engine as AnswerSuggestionItem['engine'],
          model: String(payload.model || ''),
          direct_answer: String(payload.direct_answer || ''),
          full_markdown: String(payload.full_markdown || ''),
          structured_json: payload.structured_json as AnswerSuggestionItem['structured_json'],
          evidence_refs_json:
            (payload.evidence_refs as AnswerSuggestionItem['evidence_refs_json']) ?? [],
          confidence: (payload.confidence as AnswerSuggestionItem['confidence']) || 'medium',
          confidence_score: Number(payload.confidence_score ?? 0.5),
          status: 'completed',
          latency_ms: Number(payload.latency_ms ?? 0),
          created_at: ev.timestamp,
        };
        return {
          streamingTextByQuestion: {
            ...state.streamingTextByQuestion,
            [qId]: completed.full_markdown,
          },
          activeSession: {
            ...cur,
            questions: cur.questions.map((q) =>
              q.id === qId ? { ...q, status: 'answered' } : q
            ),
            answers: [...cur.answers.filter((a) => a.id !== aId), completed],
          },
        };
      }

      if (type === 'answer.error') {
        const qId = String(payload.question_id || '');
        const msg = String(payload.message || 'Answer error');
        return {
          bannerError: msg,
          activeSession: {
            ...cur,
            answers: cur.answers.map((a) =>
              a.question_id === qId && a.status === 'streaming'
                ? { ...a, status: 'error', error_message: msg }
                : a
            ),
          },
        };
      }

      if (type === 'session.paused' || type === 'session.resumed' || type === 'session.stopped') {
        return {
          activeSession: {
            ...cur,
            status: payload.status as SessionSummary['status'],
            total_active_seconds: Number(payload.total_active_seconds ?? cur.total_active_seconds),
          },
        };
      }

      return state;
    });
  },
}));

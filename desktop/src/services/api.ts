import type {
  AnalyticsReport,
  AppSettings,
  DatabaseStats,
  HealthResponse,
  InterviewNoteItem,
  KnowledgeDocument,
  MockPrepareResponse,
  MockQuestionResponse,
  ProjectExtractionResponse,
  ProjectProfile,
  QuestionDifficulty,
  QuestionItem,
  RetrievalHit,
  SessionDetail,
  SessionSummary,
  SessionType,
  SpeakResponse,
  UsageSummary,
} from '../types';

export const API_BASE = 'http://127.0.0.1:8765';
export const WS_BASE = 'ws://127.0.0.1:8765';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthResponse>('/api/health'),

  // Sessions
  listSessions: () => request<SessionSummary[]>('/api/sessions'),
  createSession: (payload: {
    title: string;
    role_title?: string;
    company?: string;
    session_type: SessionType;
    audio_consent_granted: boolean;
    mic_device?: string | null;
    system_audio_device?: string | null;
  }) => request<SessionSummary>('/api/sessions', { method: 'POST', body: JSON.stringify(payload) }),
  getSession: (id: string) => request<SessionDetail>(`/api/sessions/${id}`),
  updateSession: (id: string, payload: Record<string, unknown>) =>
    request<SessionSummary>(`/api/sessions/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  pauseSession: (id: string) =>
    request<SessionSummary>(`/api/sessions/${id}/pause`, { method: 'POST' }),
  resumeSession: (id: string) =>
    request<SessionSummary>(`/api/sessions/${id}/resume`, { method: 'POST' }),
  stopSession: (id: string) =>
    request<SessionSummary>(`/api/sessions/${id}/stop`, { method: 'POST' }),
  deleteSession: (id: string) => request<void>(`/api/sessions/${id}`, { method: 'DELETE' }),
  askQuestion: (
    sessionId: string,
    payload: {
      question_text: string;
      category_override?: 'hr' | 'technical' | 'coding' | 'system_design';
      parent_question_id?: string;
      coding_language?: 'python' | 'sql' | 'algorithms' | 'debugging';
    }
  ) =>
    request<QuestionItem>(`/api/sessions/${sessionId}/ask`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  prepareMockInterview: (
    sessionId: string,
    payload: {
      count?: number;
      difficulty?: QuestionDifficulty;
      job_description_text?: string;
      speak_first?: boolean;
      voice?: string;
    } = {}
  ) =>
    request<MockPrepareResponse>(`/api/sessions/${sessionId}/mock/prepare`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  nextMockQuestion: (
    sessionId: string,
    payload: {
      focus?: 'auto' | 'technical' | 'coding' | 'system_design' | 'hr';
      difficulty?: QuestionDifficulty;
      parent_question_id?: string;
      question_id?: string;
      regenerate?: boolean;
      speak?: boolean;
      voice?: string;
    } = {}
  ) =>
    request<MockQuestionResponse>(`/api/sessions/${sessionId}/mock/next-question`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  evaluateMockAnswer: (
    sessionId: string,
    payload: {
      question_id: string;
      answer_text: string;
      source?: 'microphone' | 'manual';
      record_transcript?: boolean;
    }
  ) =>
    request<{ status: string; question_id: string }>(`/api/sessions/${sessionId}/mock/evaluate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  speakText: (sessionId: string, payload: { text: string; voice?: string }) =>
    request<SpeakResponse>(`/api/sessions/${sessionId}/speak`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  triggerQuestionAnswer: (sessionId: string, questionId: string) =>
    request<{ status: string; question_id: string }>(
      `/api/sessions/${sessionId}/questions/${questionId}/answer`,
      { method: 'POST' }
    ),
  ingestTranscriptLine: (
    sessionId: string,
    payload: {
      source: 'microphone' | 'system_audio' | 'manual';
      speaker_label: 'interviewer' | 'candidate' | 'unknown';
      text: string;
      is_final?: boolean;
      auto_generate_answer?: boolean;
    }
  ) =>
    request<{ transcript_id: string | null; question_id: string | null }>(
      `/api/sessions/${sessionId}/transcripts/ingest`,
      { method: 'POST', body: JSON.stringify(payload) }
    ),
  cancelAnswer: (sessionId: string) =>
    request<{ cancelled: boolean }>(`/api/sessions/${sessionId}/answers/cancel`, { method: 'POST' }),

  // Notes
  createNote: (sessionId: string, payload: { content: string; question_id?: string; tag?: string }) =>
    request<InterviewNoteItem>(`/api/sessions/${sessionId}/notes`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateNote: (sessionId: string, noteId: string, payload: { content: string; tag?: string }) =>
    request<InterviewNoteItem>(`/api/sessions/${sessionId}/notes/${noteId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteNote: (sessionId: string, noteId: string) =>
    request<void>(`/api/sessions/${sessionId}/notes/${noteId}`, { method: 'DELETE' }),

  // Analytics
  analyzeSession: (sessionId: string) =>
    request<AnalyticsReport>(`/api/sessions/${sessionId}/analyze`, { method: 'POST' }),
  getAnalytics: (sessionId: string) =>
    request<AnalyticsReport>(`/api/sessions/${sessionId}/analytics`),

  // Knowledge Base & Profiles
  uploadDocument: (file: File, docCategory: string, title?: string) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('doc_category', docCategory);
    if (title) fd.append('title', title);
    return request<KnowledgeDocument>('/api/knowledge/upload', { method: 'POST', body: fd });
  },
  listDocuments: () => request<KnowledgeDocument[]>('/api/knowledge/documents'),
  reindexDocument: (id: string) =>
    request<KnowledgeDocument>(`/api/knowledge/documents/${id}/reindex`, { method: 'POST' }),
  deleteDocument: (id: string) =>
    request<void>(`/api/knowledge/documents/${id}`, { method: 'DELETE' }),
  extractProjects: (documentId: string) =>
    request<ProjectExtractionResponse>(`/api/knowledge/documents/${documentId}/extract-projects`, {
      method: 'POST',
    }),
  reindexAll: () =>
    request<{ documents_reindexed: number; profiles_embedded: number }>(
      '/api/knowledge/reindex-all',
      { method: 'POST' }
    ),
  searchKnowledge: (query: string, topK = 5, docCategory?: string) =>
    request<RetrievalHit[]>('/api/knowledge/search', {
      method: 'POST',
      body: JSON.stringify({ query, top_k: topK, doc_category: docCategory || null }),
    }),
  listProfiles: () => request<ProjectProfile[]>('/api/knowledge/profiles'),
  createProfile: (payload: Partial<ProjectProfile>) =>
    request<ProjectProfile>('/api/knowledge/profiles', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateProfile: (id: string, payload: Partial<ProjectProfile>) =>
    request<ProjectProfile>(`/api/knowledge/profiles/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteProfile: (id: string) =>
    request<void>(`/api/knowledge/profiles/${id}`, { method: 'DELETE' }),

  // Settings, Usage & Privacy
  getSettings: () => request<AppSettings>('/api/settings'),
  updateSettings: (payload: Record<string, unknown>) =>
    request<AppSettings>('/api/settings', { method: 'PUT', body: JSON.stringify(payload) }),
  getUsage: () => request<UsageSummary>('/api/settings/usage'),
  getDatabaseStats: () => request<DatabaseStats>('/api/settings/database/stats'),
  runMigrations: () =>
    request<{ status: string }>('/api/settings/database/migrate', { method: 'POST' }),
  purgeLocalData: (includeProfiles = false, includeSettings = false) =>
    request<Record<string, unknown>>(
      `/api/privacy/purge?include_profiles=${includeProfiles}&include_settings=${includeSettings}`,
      { method: 'DELETE' }
    ),
};

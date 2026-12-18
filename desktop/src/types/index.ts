export type SessionStatus = 'active' | 'paused' | 'stopped';
export type SessionType = 'mixed' | 'technical' | 'coding' | 'system_design' | 'hr';
export type QuestionCategory = 'hr' | 'technical' | 'coding' | 'system_design';
export type QuestionDifficulty = 'default' | 'easy' | 'medium' | 'difficult';
export type QuestionDifficultyLevel = 'easy' | 'medium' | 'difficult';
export type EngineType = 'answer' | 'coding' | 'system_design' | 'hr' | 'mock_eval';
export type NavTab =
  | 'dashboard'
  | 'interview'
  | 'knowledge'
  | 'history'
  | 'analytics'
  | 'settings';

export interface HealthResponse {
  status: string;
  database: boolean;
  chroma: boolean;
  openai_configured: boolean;
  raw_audio_persistence: boolean;
  bind_host: string;
  bind_port: number;
}

export interface AudioStatusPayload {
  source: 'microphone' | 'system_audio';
  active: boolean;
  device_name?: string | null;
  rms_db: number;
  peak_db: number;
  clipping: boolean;
  buffer_fill_pct: number;
  echo_suppressed_frames: number;
  sample_rate: number;
  health: 'healthy' | 'quiet' | 'clipping' | 'echo_suppressed' | 'inactive';
}

export interface AudioErrorPayload {
  source: 'microphone' | 'system_audio' | 'pipeline';
  code: string;
  message: string;
  recoverable: boolean;
}

export interface TranscriptItem {
  id: string;
  session_id: string;
  source: 'microphone' | 'system_audio' | 'manual';
  speaker_label: string;
  text: string;
  is_final: boolean;
  start_ms: number;
  end_ms: number;
  confidence?: number | null;
  provider: string;
  model: string;
  is_echo_suppressed?: boolean;
  created_at: string;
}

export interface QuestionItem {
  id: string;
  session_id: string;
  transcript_id?: string | null;
  question_text: string;
  category: QuestionCategory;
  subcategory?: string | null;
  is_follow_up: boolean;
  parent_question_id?: string | null;
  context_summary?: string | null;
  difficulty?: QuestionDifficultyLevel;
  confidence: number;
  status: string;
  created_at: string;
}

export interface EvidenceRef {
  chunk_id: string;
  source_type: 'document' | 'project_profile';
  title: string;
  doc_category: string;
  section_title?: string | null;
  similarity_score: number;
  snippet: string;
}

export interface StructuredAnswerData {
  engine: EngineType;
  direct_answer?: string;
  sections: Record<string, string>;
  code_blocks?: Array<{ language: string; code: string }>;
  mermaid_diagram?: string | null;
  mode?: string;
  overall_score?: number;
  rubric?: {
    technical_accuracy?: number;
    kb_grounding?: number;
    depth_tradeoffs?: number;
    clarity?: number;
  };
  strengths?: string[];
  missed_points?: string[];
  ideal_answer?: string;
  follow_up_question?: string;
  candidate_answer?: string;
}

export interface MockQuestionResponse {
  question: QuestionItem;
  interviewer_note: string;
  audio_b64?: string | null;
  mime_type: string;
  voice?: string | null;
  tts_error?: string | null;
}

export interface PrepBrief {
  candidate_skills: string[];
  jd_focus_areas: string[];
  prep_summary: string;
}

export interface MockPrepareResponse {
  questions: QuestionItem[];
  prep_brief: PrepBrief;
  active_question?: QuestionItem | null;
  audio_b64?: string | null;
  mime_type: string;
  voice?: string | null;
  tts_error?: string | null;
}

export interface SpeakResponse {
  audio_b64: string;
  mime_type: string;
  voice: string;
  model: string;
  latency_ms: number;
}

export interface AnswerSuggestionItem {
  id: string;
  session_id: string;
  question_id: string;
  engine: EngineType;
  model: string;
  direct_answer?: string | null;
  full_markdown: string;
  structured_json?: StructuredAnswerData | null;
  evidence_refs_json?: EvidenceRef[] | null;
  confidence: 'high' | 'medium' | 'low';
  confidence_score: number;
  status: 'streaming' | 'completed' | 'cancelled' | 'error';
  latency_ms: number;
  error_message?: string | null;
  created_at: string;
}

export interface InterviewNoteItem {
  id: string;
  session_id: string;
  question_id?: string | null;
  content: string;
  tag?: string | null;
  created_at: string;
  updated_at: string;
}

export interface SessionSummary {
  id: string;
  title: string;
  role_title?: string | null;
  company?: string | null;
  session_type: SessionType;
  status: SessionStatus;
  audio_consent_granted: boolean;
  mic_device?: string | null;
  system_audio_device?: string | null;
  started_at: string;
  paused_at?: string | null;
  ended_at?: string | null;
  total_active_seconds: number;
  summary?: string | null;
  completeness_score?: number | null;
  created_at: string;
  updated_at: string;
}

export interface AnalyticsReport {
  session_id: string;
  completeness_score: number;
  question_count: number;
  answered_count: number;
  missing_concepts: string[];
  communication_feedback: string[];
  technical_gaps: string[];
  interview_summary: string;
  improvement_plan: Array<{ topic: string; priority: string; action: string }>;
  per_question_scores: Array<{
    question_id: string;
    question_text: string;
    category: string;
    score: number;
    has_suggested_answer: boolean;
    candidate_spoke: boolean;
  }>;
  generated_at: string;
}

export interface SessionDetail extends SessionSummary {
  analytics_json?: (AnalyticsReport & { prep_brief?: PrepBrief }) | null;
  transcripts: TranscriptItem[];
  questions: QuestionItem[];
  answers: AnswerSuggestionItem[];
  notes: InterviewNoteItem[];
}

export interface KnowledgeDocument {
  id: string;
  title: string;
  filename: string;
  file_type: string;
  doc_category: 'resume' | 'job_description' | 'project' | 'general';
  content_hash: string;
  extracted_metadata_json?: Record<string, unknown> | null;
  chunk_count: number;
  index_status: string;
  error_message?: string | null;
  extracted_projects_count?: number;
  extracted_project_names?: string[];
  project_extraction_status?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectExtractionResponse {
  document_id: string;
  status: string;
  extracted_projects_count: number;
  extracted_project_names: string[];
  profiles: ProjectProfile[];
}

export interface RetrievalHit {
  chunk_id: string;
  source_type: 'document' | 'project_profile';
  source_id: string;
  title: string;
  doc_category: string;
  section_title?: string | null;
  content: string;
  similarity_score: number;
  metadata: Record<string, unknown>;
}

export interface ProjectProfile {
  id: string;
  slug: string;
  name: string;
  domain: string;
  cloud_platform: string;
  business_problem: string;
  implemented_architecture_json: string[];
  proposed_architecture_json: string[];
  main_workflow_json: string[];
  interview_focus_json: string[];
  source_accuracy_notes: string;
  is_seeded: boolean;
  indexed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AppSettings {
  openai_configured: boolean;
  openai_api_key_masked?: string | null;
  openai_responses_model: string;
  openai_fast_model: string;
  openai_transcription_provider: string;
  openai_transcription_model: string;
  openai_tts_model?: string;
  openai_tts_voice?: string;
  openai_embedding_model: string;
  auto_generate_answers: boolean;
  auto_speak_questions?: boolean;
  auto_speak_feedback?: boolean;
  require_explicit_audio_consent: boolean;
  mic_device_id?: string | null;
  system_audio_device_id?: string | null;
  window_opacity: number;
  always_on_top: boolean;
  compact_mode: boolean;
  shortcuts: Record<string, string>;
}

export interface UsageSummary {
  total_calls: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
  total_audio_seconds: number;
  total_estimated_cost_usd: number;
  by_model: Array<{
    model: string;
    calls: number;
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
    audio_seconds: number;
    estimated_cost_usd: number;
  }>;
}

export interface DatabaseStats {
  sessions: number;
  transcripts: number;
  questions: number;
  answers: number;
  notes: number;
  documents: number;
  chunks: number;
  project_profiles: number;
  usage_records: number;
  raw_audio_files_on_disk: number;
}

export interface MacPermissionStatus {
  microphone: string;
  system_audio: string;
  core_audio_tap_supported: boolean;
  macos_version: string;
  helper_available: boolean;
  error?: string;
}

export interface AudioDeviceInfo {
  id: string;
  name: string;
  kind: 'microphone' | 'system_audio' | 'output';
  channels: number;
  sample_rate: number;
  is_default: boolean;
  available: boolean;
}

export type ServerWSEventType =
  | 'audio.status'
  | 'audio.error'
  | 'transcript.partial'
  | 'transcript.final'
  | 'question.detected'
  | 'question.classified'
  | 'answer.started'
  | 'answer.delta'
  | 'answer.completed'
  | 'answer.error'
  | 'session.paused'
  | 'session.resumed'
  | 'session.stopped';

export interface ServerWSEvent<T = Record<string, unknown>> {
  type: ServerWSEventType;
  session_id: string;
  timestamp: string;
  payload: T;
}

declare global {
  interface Window {
    copilotAPI?: {
      window: {
        getState: () => Promise<{
          alwaysOnTop: boolean;
          opacity: number;
          compactMode: boolean;
          visible: boolean;
        }>;
        setOpacity: (opacity: number) => Promise<{
          alwaysOnTop: boolean;
          opacity: number;
          compactMode: boolean;
          visible: boolean;
        }>;
        setAlwaysOnTop: (flag: boolean) => Promise<{
          alwaysOnTop: boolean;
          opacity: number;
          compactMode: boolean;
          visible: boolean;
        }>;
        setCompact: (compact: boolean) => Promise<{
          alwaysOnTop: boolean;
          opacity: number;
          compactMode: boolean;
          visible: boolean;
        }>;
        toggleVisibility: () => Promise<unknown>;
        onStateChanged: (
          cb: (state: {
            alwaysOnTop: boolean;
            opacity: number;
            compactMode: boolean;
            visible: boolean;
          }) => void
        ) => () => void;
      };
      audio: {
        getPermissions: () => Promise<MacPermissionStatus>;
        requestPermission: (kind: 'mic' | 'system') => Promise<Record<string, unknown>>;
        listDevices: () => Promise<AudioDeviceInfo[]>;
        startCapture: (
          source: 'microphone' | 'system_audio',
          deviceId?: string | null
        ) => Promise<{ started: boolean; error?: string }>;
        stopCapture: (source?: 'microphone' | 'system_audio') => Promise<{ stopped: boolean }>;
        openPrivacySettings: (kind?: 'mic' | 'system') => Promise<{ opened: boolean }>;
        onAudioFrame: (
          cb: (frame: {
            type: 'audio';
            source: 'microphone' | 'system_audio';
            timestamp_ms: number;
            sample_rate: number;
            channels: number;
            pcm_b64: string;
          }) => void
        ) => () => void;
        onAudioError: (cb: (err: AudioErrorPayload) => void) => () => void;
        onCaptureReady: (cb: (info: Record<string, string>) => void) => () => void;
        onCaptureStopped: (cb: (info: Record<string, unknown>) => void) => () => void;
      };
      shortcuts: {
        get: () => Promise<Record<string, string>>;
        update: (cfg: Record<string, string>) => Promise<{
          registered: Record<string, string>;
          warnings: string[];
        }>;
        onTriggered: (cb: (ev: { action: string }) => void) => () => void;
      };
      dialog: {
        pickKnowledgeFile: () => Promise<{ filename: string; base64: string } | null>;
      };
    };
  }
}

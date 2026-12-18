import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AnswerEnginePanel } from '../features/answers/AnswerEnginePanel';
import { DashboardView } from '../features/dashboard/DashboardView';
import { SettingsView } from '../features/settings/SettingsView';
import { useCopilotStore } from '../stores/useCopilotStore';
import type { AnswerSuggestionItem, QuestionItem } from '../types';

// Mock mermaid so jsdom doesn't try SVG layout measurements
vi.mock('mermaid', () => ({
  default: {
    initialize: vi.fn(),
    render: vi.fn().mockResolvedValue({ svg: '<svg data-testid="mermaid-svg"></svg>' }),
  },
}));

describe('Interview Copilot Desktop Store & UI', () => {
  beforeEach(() => {
    useCopilotStore.setState({
      activeTab: 'dashboard',
      health: {
        status: 'ok',
        database: true,
        chroma: true,
        openai_configured: true,
        raw_audio_persistence: false,
        bind_host: '127.0.0.1',
        bind_port: 8765,
      },
      settings: {
        openai_configured: true,
        openai_api_key_masked: 'sk-ab...1234',
        openai_responses_model: 'gpt-4o',
        openai_fast_model: 'gpt-4o-mini',
        openai_transcription_provider: 'openai',
        openai_transcription_model: 'gpt-4o-mini-transcribe',
        openai_embedding_model: 'text-embedding-3-small',
        auto_generate_answers: true,
        require_explicit_audio_consent: true,
        window_opacity: 0.94,
        always_on_top: true,
        compact_mode: false,
        shortcuts: { toggle_compact: 'CommandOrControl+Shift+Space' },
      },
      sessions: [],
      profiles: [],
      activeSession: null,
      streamingTextByQuestion: {},
      audioError: null,
      bannerError: null,
    });
  });

  it('processes typed WebSocket lifecycle events cleanly in Zustand store', () => {
    const sid = 'sess-1';
    useCopilotStore.setState({
      activeSession: {
        id: sid,
        title: 'Test Session',
        session_type: 'mixed',
        status: 'active',
        audio_consent_granted: true,
        started_at: new Date().toISOString(),
        total_active_seconds: 0,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        transcripts: [],
        questions: [],
        answers: [],
        notes: [],
      },
    });

    const handle = useCopilotStore.getState().handleWSEvent;
    handle({
      type: 'transcript.final',
      session_id: sid,
      timestamp: new Date().toISOString(),
      payload: {
        transcript_id: 'tr-1',
        source: 'system_audio',
        speaker_label: 'interviewer',
        text: 'Explain Sherlook AI retrieval.',
        is_final: true,
      },
    });
    handle({
      type: 'question.detected',
      session_id: sid,
      timestamp: new Date().toISOString(),
      payload: {
        question_id: 'q-1',
        question_text: 'Explain Sherlook AI retrieval.',
        is_follow_up: false,
      },
    });
    handle({
      type: 'answer.started',
      session_id: sid,
      timestamp: new Date().toISOString(),
      payload: { answer_id: 'a-1', question_id: 'q-1', engine: 'answer', model: 'gpt-4o' },
    });
    handle({
      type: 'answer.delta',
      session_id: sid,
      timestamp: new Date().toISOString(),
      payload: { answer_id: 'a-1', question_id: 'q-1', delta: 'Direct answer chunk' },
    });
    handle({
      type: 'answer.completed',
      session_id: sid,
      timestamp: new Date().toISOString(),
      payload: {
        answer_id: 'a-1',
        question_id: 'q-1',
        engine: 'answer',
        model: 'gpt-4o',
        direct_answer: 'Sherlook AI uses Azure AI Search.',
        full_markdown: '## Direct Answer\nSherlook AI uses Azure AI Search.',
        structured_json: { engine: 'answer', sections: { 'Direct Answer': 'Sherlook AI uses Azure AI Search.' } },
        evidence_refs: [],
        confidence: 'high',
        confidence_score: 0.9,
        latency_ms: 140,
      },
    });
    handle({
      type: 'session.paused',
      session_id: sid,
      timestamp: new Date().toISOString(),
      payload: { status: 'paused', total_active_seconds: 12 },
    });

    const cur = useCopilotStore.getState().activeSession!;
    expect(cur.transcripts).toHaveLength(1);
    expect(cur.questions).toHaveLength(1);
    expect(cur.answers[0].status).toBe('completed');
    expect(cur.status).toBe('paused');
  });

  it('renders Dashboard status cards and session start controls', () => {
    render(<DashboardView />);
    expect(screen.getByText('Connected (127.0.0.1:8765)')).toBeInTheDocument();
    expect(screen.getByText('Start Session')).toBeInTheDocument();
  });

  it('renders structured Answer Engine output with Direct Answer and Implemented vs Proposed', () => {
    const q: QuestionItem = {
      id: 'q-1',
      session_id: 's-1',
      question_text: 'How did you design Sherlook AI?',
      category: 'technical',
      is_follow_up: false,
      confidence: 0.9,
      status: 'answered',
      created_at: new Date().toISOString(),
    };
    const a: AnswerSuggestionItem = {
      id: 'a-1',
      session_id: 's-1',
      question_id: 'q-1',
      engine: 'answer',
      model: 'gpt-4o',
      direct_answer: 'We built Sherlook AI on Azure App Service with FastAPI and Azure AI Search.',
      full_markdown:
        'We built Sherlook AI on Azure App Service with FastAPI and Azure AI Search.\n\nImplemented: PostgreSQL, Functions. Proposed: Service Bus and Redis.',
      evidence_refs_json: [
        {
          chunk_id: 'profile:sherlook-ai',
          source_type: 'project_profile',
          title: 'Sherlook AI',
          doc_category: 'project',
          similarity_score: 0.88,
          snippet: 'Azure OpenAI + Azure AI Search',
        },
      ],
      confidence: 'high',
      confidence_score: 0.88,
      status: 'completed',
      latency_ms: 210,
      created_at: new Date().toISOString(),
    };

    render(<AnswerEnginePanel question={q} answer={a} />);
    expect(
      screen.getByText(/We built Sherlook AI on Azure App Service/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/Implemented: PostgreSQL, Functions/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Evidence Sources/i }));
    expect(screen.getByText('Sherlook AI')).toBeInTheDocument();
  });

  it('renders masked OpenAI key state in Settings without exposing raw secret', () => {
    render(<SettingsView />);
    expect(screen.getByText(/Key Stored \(sk-ab...1234\)/)).toBeInTheDocument();
    const input = screen.getByLabelText(/Update OpenAI API Key/i) as HTMLInputElement;
    expect(input.type).toBe('password');
    expect(input.value).toBe('');
  });
});

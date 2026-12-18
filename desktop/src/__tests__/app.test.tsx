import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AnswerEnginePanel } from '../features/answers/AnswerEnginePanel';
import { DashboardView } from '../features/dashboard/DashboardView';
import { InterviewWorkspace } from '../features/interview/InterviewWorkspace';
import { KnowledgeBaseView } from '../features/knowledge-base/KnowledgeBaseView';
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
        openai_tts_model: 'gpt-4o-mini-tts',
        openai_tts_voice: 'coral',
        openai_embedding_model: 'text-embedding-3-small',
        auto_generate_answers: true,
        auto_speak_questions: true,
        auto_speak_feedback: false,
        require_explicit_audio_consent: true,
        window_opacity: 0.94,
        always_on_top: true,
        compact_mode: false,
        shortcuts: { toggle_compact: 'CommandOrControl+Shift+Space' },
      },
      sessions: [],
      profiles: [],
      activeSession: null,
      plannedQuestionCount: 6,
      selectedDifficulty: 'default',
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

  it('renders Dashboard status cards, question count/difficulty controls, and session start controls', () => {
    render(<DashboardView />);
    expect(screen.getByText('Connected (127.0.0.1:8765)')).toBeInTheDocument();
    expect(screen.getByLabelText(/Target Job Description/i)).toBeInTheDocument();
    const countInput = screen.getByLabelText(/Number of Questions/i) as HTMLInputElement;
    fireEvent.change(countInput, { target: { value: '15' } });
    fireEvent.click(screen.getByRole('button', { name: 'Difficult' }));
    expect(useCopilotStore.getState().plannedQuestionCount).toBe(15);
    expect(useCopilotStore.getState().selectedDifficulty).toBe('difficult');
    expect(screen.getByText(/15 tailored difficult questions/i)).toBeInTheDocument();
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

  it('renders masked OpenAI key state and female voice selector in Settings', () => {
    render(<SettingsView />);
    expect(screen.getByText(/Key Stored \(sk-ab...1234\)/)).toBeInTheDocument();
    expect(screen.getByDisplayValue(/coral/i)).toBeInTheDocument();
    const input = screen.getByLabelText(/Update OpenAI API Key/i) as HTMLInputElement;
    expect(input.type).toBe('password');
    expect(input.value).toBe('');
  });

  it('renders mock evaluation accuracy scorecard and interview voice room controls', () => {
    const q: QuestionItem = {
      id: 'q-eval',
      session_id: 's-eval',
      question_text: 'Why separate PostgreSQL from Azure AI Search in Sherlook AI?',
      category: 'technical',
      difficulty: 'difficult',
      is_follow_up: false,
      confidence: 0.92,
      status: 'answered',
      created_at: new Date().toISOString(),
    };
    const evalAnswer: AnswerSuggestionItem = {
      id: 'a-eval',
      session_id: 's-eval',
      question_id: 'q-eval',
      engine: 'mock_eval',
      model: 'gpt-4o',
      direct_answer: 'Strong ACID vs hybrid vector boundary explanation.',
      full_markdown: '## Score: 86/100\n\n## What You Nailed\n- Separated OLTP and RAG indexes.',
      structured_json: {
        engine: 'mock_eval',
        mode: 'mock_evaluation',
        overall_score: 86,
        rubric: {
          technical_accuracy: 22,
          kb_grounding: 22,
          depth_tradeoffs: 21,
          clarity: 21,
        },
        ideal_answer: 'In Sherlook AI, PostgreSQL manages transactional case audits while Azure AI Search indexes RFPs.',
        sections: {},
      },
      confidence: 'high',
      confidence_score: 0.86,
      status: 'completed',
      latency_ms: 195,
      created_at: new Date().toISOString(),
    };

    render(
      <AnswerEnginePanel
        question={q}
        answer={evalAnswer}
        onFollowUpProbe={vi.fn()}
        onNextQuestion={vi.fn()}
        onSpeakText={vi.fn()}
      />
    );
    expect(screen.getByText('Accuracy Score: 86/100')).toBeInTheDocument();
    expect(screen.getByText('Difficult')).toBeInTheDocument();
    expect(screen.getByText('Tech Accuracy: 22/25')).toBeInTheDocument();
    expect(screen.getByText('Resume & JD: 22/25')).toBeInTheDocument();
    expect(screen.getByText('Hear Ideal Answer')).toBeInTheDocument();

    useCopilotStore.setState({
      activeSession: {
        id: 's-eval',
        title: 'AI Voice Mock Session',
        session_type: 'mixed',
        status: 'active',
        audio_consent_granted: true,
        started_at: new Date().toISOString(),
        total_active_seconds: 0,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        transcripts: [],
        questions: [q],
        answers: [evalAnswer],
        notes: [],
      },
      selectedQuestionId: 'q-eval',
    });

    cleanup();
    render(<InterviewWorkspace />);
    expect(screen.getByText('Prepare Plan (6 Qs)')).toBeInTheDocument();
    expect(screen.getAllByText('Difficult').length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText('Next Mock Question').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Speak Answer')).toBeInTheDocument();
    expect(screen.queryByText(/Capture Screen/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Listen Interviewer/i)).not.toBeInTheDocument();
  });

  it('renders dynamic Project Knowledge empty state, + Add Project form, and Resume Extract Projects button', () => {
    useCopilotStore.setState({
      profiles: [],
      documents: [
        {
          id: 'doc-cv',
          title: 'My Resume',
          filename: 'my_resume.pdf',
          file_type: 'pdf',
          doc_category: 'resume',
          content_hash: 'abc123',
          chunk_count: 5,
          index_status: 'indexed',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
      ],
    });
    render(<KnowledgeBaseView />);
    expect(screen.getByText(/Project Knowledge \(0\)/i)).toBeInTheDocument();
    expect(screen.getByText(/No Projects in Knowledge Base Yet/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Extract Projects$/i })).toBeInTheDocument();
    const addButtons = screen.getAllByRole('button', { name: /Add Project/i });
    expect(addButtons.length).toBeGreaterThanOrEqual(1);
    fireEvent.click(addButtons[0]);
    expect(screen.getByText('Add Project to Knowledge Base')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Save & Index Project/i })).toBeInTheDocument();
  });
});

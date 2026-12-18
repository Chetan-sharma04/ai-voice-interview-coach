import {
  ArrowRight,
  ChevronDown,
  ChevronRight,
  MessageSquarePlus,
  Sparkles,
  StopCircle,
  Volume2,
} from 'lucide-react';
import { useState } from 'react';
import { MarkdownRenderer } from '../../components/MarkdownRenderer';
import { api } from '../../services/api';
import { useCopilotStore } from '../../stores/useCopilotStore';
import type { AnswerSuggestionItem, QuestionItem } from '../../types';
import {
  difficultyBadgeClass,
  formatDifficultyLabel,
  resolveQuestionDifficulty,
} from '../../utils/questionMeta';

interface AnswerPanelProps {
  question: QuestionItem | null;
  answer: AnswerSuggestionItem | null;
  streamingText?: string;
  onFollowUpProbe?: (parentQuestionId: string) => void;
  onNextQuestion?: () => void;
  onSpeakText?: (questionId: string, text: string) => void;
}

export function AnswerEnginePanel({
  question,
  answer,
  streamingText,
  onFollowUpProbe,
  onNextQuestion,
  onSpeakText,
}: AnswerPanelProps) {
  const activeSession = useCopilotStore((s) => s.activeSession);
  const askManualQuestion = useCopilotStore((s) => s.askManualQuestion);
  const [showEvidence, setShowEvidence] = useState(false);

  if (!question) {
    return (
      <div className="card muted" style={{ padding: 20 }}>
        <strong style={{ color: 'var(--text-primary)', display: 'block', marginBottom: 6 }}>
          Ready for Mock Interview Practice
        </strong>
        Click <strong>Next Mock Question</strong> on the left to let the AI Interviewer read your
        Resume, Job Description, and Project Profiles, speak a realistic question aloud, and evaluate
        your spoken accuracy in real time.
      </div>
    );
  }

  const isStreaming = answer?.status === 'streaming';
  const evidence = answer?.evidence_refs_json || [];
  const displayMarkdown = isStreaming
    ? streamingText || ''
    : answer?.full_markdown || answer?.direct_answer || '';

  const isMockEval =
    answer?.engine === 'mock_eval' || answer?.structured_json?.mode === 'mock_evaluation';
  const evalScore =
    typeof answer?.structured_json?.overall_score === 'number'
      ? Math.round(answer.structured_json.overall_score)
      : answer
        ? Math.round(answer.confidence_score * 100)
        : null;
  const rubric = answer?.structured_json?.rubric;

  const qDifficulty = resolveQuestionDifficulty(question);
  const diffLabel = formatDifficultyLabel(qDifficulty);
  const diffClass = difficultyBadgeClass(qDifficulty);

  const confClass =
    answer?.confidence === 'high'
      ? 'pill-emerald'
      : answer?.confidence === 'medium'
        ? 'pill-amber'
        : 'pill-rose';

  return (
    <div className="answer-unified">
      <div className="row-between" style={{ flexWrap: 'wrap' }}>
        <div className="row" style={{ flexWrap: 'wrap' }}>
          <span className="pill pill-indigo">{question.category.replace('_', ' ').toUpperCase()}</span>
          <span className={`pill ${diffClass}`}>{diffLabel}</span>
          {question.is_follow_up && <span className="pill pill-amber">Follow-up Probe</span>}
          {answer && answer.status === 'completed' && (
            <span className={`pill ${confClass}`}>
              {isMockEval && evalScore !== null
                ? `Accuracy Score: ${evalScore}/100`
                : `${answer.confidence} grounding (${Math.round(answer.confidence_score * 100)}%)`}
            </span>
          )}
          {answer?.latency_ms ? <span className="muted">{answer.latency_ms} ms</span> : null}
        </div>

        <div className="row">
          {isStreaming && activeSession && (
            <button
              type="button"
              className="btn btn-danger btn-sm"
              onClick={() => void api.cancelAnswer(activeSession.id)}
            >
              <StopCircle size={13} />
              Stop
            </button>
          )}
          {!isStreaming && onFollowUpProbe && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onFollowUpProbe(question.id)}
              title="Have AI interviewer speak a targeted follow-up probing any gap"
            >
              <MessageSquarePlus size={12} />
              Follow-Up Probe
            </button>
          )}
          {!isStreaming && !onFollowUpProbe && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() =>
                void askManualQuestion({
                  question_text: `Follow-up on: ${question.question_text}`,
                  parent_question_id: question.id,
                })
              }
            >
              <Sparkles size={12} />
              Follow-up
            </button>
          )}
        </div>
      </div>

      <div
        style={{
          fontSize: 14,
          fontWeight: 600,
          color: 'var(--text-primary)',
          paddingBottom: 10,
          borderBottom: '1px solid var(--border-subtle)',
        }}
      >
        {question.question_text}
      </div>

      {!answer && (
        <div className="card muted" style={{ padding: 14 }}>
          Waiting for your spoken or written answer on the left. Click <strong>Speak Answer</strong>{' '}
          (Mic) or type your response and click <strong>Grade Answer</strong> to see your accuracy score
          and gap feedback.
        </div>
      )}

      {isMockEval && answer?.status === 'completed' && rubric && Object.keys(rubric).length > 0 && (
        <div className="grid-4" style={{ gap: 6 }}>
          {typeof rubric.technical_accuracy === 'number' && (
            <div className="pill">Tech Accuracy: {rubric.technical_accuracy}/25</div>
          )}
          {typeof rubric.kb_grounding === 'number' && (
            <div className="pill">Resume &amp; JD: {rubric.kb_grounding}/25</div>
          )}
          {typeof rubric.depth_tradeoffs === 'number' && (
            <div className="pill">Trade-offs: {rubric.depth_tradeoffs}/25</div>
          )}
          {typeof rubric.clarity === 'number' && (
            <div className="pill">Clarity: {rubric.clarity}/25</div>
          )}
        </div>
      )}

      {answer?.status === 'error' && (
        <div
          style={{
            padding: '10px 12px',
            borderRadius: 8,
            border: '1px solid var(--accent-rose)',
            background: 'rgba(190, 18, 60, 0.14)',
          }}
        >
          <strong style={{ color: 'var(--accent-rose)' }}>Error: </strong>
          <span>{answer.error_message}</span>
        </div>
      )}

      {isStreaming && !displayMarkdown && (
        <div className="muted">
          Comparing your answer against Resume, JD, and Project Profiles...
        </div>
      )}

      {displayMarkdown && (
        <div style={{ fontSize: 13.5, lineHeight: 1.65, color: '#e2e8f0' }}>
          <MarkdownRenderer markdown={displayMarkdown} />
        </div>
      )}

      {!isStreaming && answer?.status === 'completed' && (
        <div className="row" style={{ flexWrap: 'wrap' }}>
          {onSpeakText && answer.structured_json?.ideal_answer && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() =>
                onSpeakText(question.id, answer.structured_json?.ideal_answer || '')
              }
              title="Listen to recommended Principal-Architect answer in AI voice"
            >
              <Volume2 size={12} /> Hear Ideal Answer
            </button>
          )}
          {onNextQuestion && (
            <button type="button" className="btn btn-sm btn-primary" onClick={onNextQuestion}>
              Next Mock Question <ArrowRight size={12} />
            </button>
          )}
        </div>
      )}

      {!isStreaming && answer?.status === 'completed' && evidence.length > 0 && (
        <div className="answer-section">
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setShowEvidence((prev) => !prev)}
          >
            {showEvidence ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
            Evidence Sources ({evidence.length})
          </button>

          {showEvidence && (
            <div className="stack-sm" style={{ marginTop: 8 }}>
              {evidence.map((ev) => (
                <div
                  key={ev.chunk_id}
                  style={{
                    padding: '8px 10px',
                    borderRadius: 8,
                    background: 'rgba(9, 14, 25, 0.72)',
                    border: '1px solid var(--border-subtle)',
                  }}
                >
                  <div className="row-between">
                    <strong>{ev.title}</strong>
                    <span className="pill">
                      {ev.doc_category} · {Math.round(ev.similarity_score * 100)}%
                    </span>
                  </div>
                  <div className="muted" style={{ marginTop: 3 }}>
                    {ev.snippet}...
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

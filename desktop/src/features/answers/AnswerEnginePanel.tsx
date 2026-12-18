import { ChevronDown, ChevronRight, Sparkles, StopCircle } from 'lucide-react';
import { useState } from 'react';
import { MarkdownRenderer } from '../../components/MarkdownRenderer';
import { api } from '../../services/api';
import { useCopilotStore } from '../../stores/useCopilotStore';
import type { AnswerSuggestionItem, QuestionItem } from '../../types';

interface AnswerPanelProps {
  question: QuestionItem | null;
  answer: AnswerSuggestionItem | null;
  streamingText?: string;
}

export function AnswerEnginePanel({ question, answer, streamingText }: AnswerPanelProps) {
  const activeSession = useCopilotStore((s) => s.activeSession);
  const askManualQuestion = useCopilotStore((s) => s.askManualQuestion);
  const [showEvidence, setShowEvidence] = useState(false);

  if (!question) {
    return (
      <div className="card muted" style={{ padding: 20 }}>
        <strong style={{ color: 'var(--text-primary)', display: 'block', marginBottom: 6 }}>
          Ready for your interview
        </strong>
        Click <strong>Listen (System Audio)</strong> to capture the interviewer, click the{' '}
        <strong>Mic</strong> button to dictate like ChatGPT, or click{' '}
        <strong>Capture Screen</strong> to solve a shared coding question.
      </div>
    );
  }

  const isStreaming = answer?.status === 'streaming';
  const evidence = answer?.evidence_refs_json || [];
  const displayMarkdown = isStreaming
    ? streamingText || ''
    : answer?.full_markdown || answer?.direct_answer || '';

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
          {question.is_follow_up && <span className="pill pill-amber">Follow-up</span>}
          {answer && answer.status === 'completed' && (
            <span className={`pill ${confClass}`}>
              {answer.confidence} grounding ({Math.round(answer.confidence_score * 100)}%)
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
          {!isStreaming && (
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
        <div className="muted">Retrieving personal profile and generating answer...</div>
      )}

      {displayMarkdown && (
        <div style={{ fontSize: 13.5, lineHeight: 1.65, color: '#e2e8f0' }}>
          <MarkdownRenderer markdown={displayMarkdown} />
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

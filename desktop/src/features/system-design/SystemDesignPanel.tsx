import { Network, Send } from 'lucide-react';
import { useState } from 'react';
import { useCopilotStore } from '../../stores/useCopilotStore';
import { AnswerEnginePanel } from '../answers/AnswerEnginePanel';
import type { AnswerSuggestionItem, QuestionItem } from '../../types';

interface SystemDesignPanelProps {
  question: QuestionItem | null;
  answer: AnswerSuggestionItem | null;
  streamingText?: string;
}

export function SystemDesignPanel({ question, answer, streamingText }: SystemDesignPanelProps) {
  const askManualQuestion = useCopilotStore((s) => s.askManualQuestion);
  const activeSession = useCopilotStore((s) => s.activeSession);
  const [prompt, setPrompt] = useState('');

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim() || !activeSession) return;
    await askManualQuestion({
      question_text: prompt.trim(),
      category_override: 'system_design',
    });
    setPrompt('');
  };

  return (
    <div className="stack-md">
      <form className="card stack-sm" onSubmit={(e) => void handleAsk(e)}>
        <div className="row">
          <Network size={15} color="var(--accent-indigo)" />
          <strong style={{ fontSize: 12.5 }}>
            System Design Engine (Requirements · Architecture · APIs · Trade-offs · Mermaid)
          </strong>
        </div>
        <div className="row">
          <input
            className="input"
            placeholder="Ask a system design prompt (e.g. Design an enterprise RAG gateway with Kafka)..."
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
          />
          <button type="submit" className="btn btn-primary btn-sm" disabled={!activeSession || !prompt.trim()}>
            <Send size={12} />
            Design
          </button>
        </div>
      </form>

      <AnswerEnginePanel question={question} answer={answer} streamingText={streamingText} />
    </div>
  );
}

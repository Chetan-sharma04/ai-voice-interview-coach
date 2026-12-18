import { Code2, Send } from 'lucide-react';
import { useState } from 'react';
import { useCopilotStore } from '../../stores/useCopilotStore';
import { AnswerEnginePanel } from '../answers/AnswerEnginePanel';
import type { AnswerSuggestionItem, QuestionItem } from '../../types';

interface CodingEnginePanelProps {
  question: QuestionItem | null;
  answer: AnswerSuggestionItem | null;
  streamingText?: string;
}

export function CodingEnginePanel({ question, answer, streamingText }: CodingEnginePanelProps) {
  const askManualQuestion = useCopilotStore((s) => s.askManualQuestion);
  const activeSession = useCopilotStore((s) => s.activeSession);
  const [mode, setMode] = useState<'python' | 'sql' | 'algorithms' | 'debugging'>('python');
  const [prompt, setPrompt] = useState('');

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim() || !activeSession) return;
    await askManualQuestion({
      question_text: prompt.trim(),
      category_override: 'coding',
      coding_language: mode,
    });
    setPrompt('');
  };

  return (
    <div className="stack-md">
      <form className="card stack-sm" onSubmit={(e) => void handleAsk(e)}>
        <div className="row-between">
          <div className="row">
            <Code2 size={15} color="var(--accent-cyan)" />
            <strong style={{ fontSize: 12.5 }}>Coding Engine (Python · SQL · Algorithms · Debugging)</strong>
          </div>
          <select
            className="select"
            style={{ width: 140 }}
            value={mode}
            onChange={(e) => setMode(e.target.value as typeof mode)}
          >
            <option value="python">Python</option>
            <option value="sql">SQL</option>
            <option value="algorithms">Algorithms</option>
            <option value="debugging">Debugging</option>
          </select>
        </div>
        <div className="row">
          <input
            className="input"
            placeholder="Paste a coding problem, SQL query, or stack trace to solve/debug..."
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
          />
          <button type="submit" className="btn btn-primary btn-sm" disabled={!activeSession || !prompt.trim()}>
            <Send size={12} />
            Solve
          </button>
        </div>
      </form>

      <AnswerEnginePanel question={question} answer={answer} streamingText={streamingText} />
    </div>
  );
}

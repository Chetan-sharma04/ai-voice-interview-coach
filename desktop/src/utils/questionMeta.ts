import type { QuestionDifficulty, QuestionDifficultyLevel, QuestionItem } from '../types';

export const DIFFICULTY_OPTIONS: Array<{
  value: QuestionDifficulty;
  label: string;
  title: string;
}> = [
  { value: 'default', label: 'Default', title: 'Any adaptive mix (Easy, Medium & Difficult)' },
  { value: 'easy', label: 'Easy', title: 'Ask Easy foundational & architecture walkthrough questions' },
  { value: 'medium', label: 'Medium', title: 'Ask Medium (Moderate) applied & trade-off questions' },
  { value: 'difficult', label: 'Difficult', title: 'Ask Difficult Principal-level failure modes & deep dives' },
];

export function resolveQuestionDifficulty(
  question: Pick<QuestionItem, 'difficulty' | 'context_summary'> | null | undefined
): QuestionDifficultyLevel {
  if (!question) return 'medium';
  const raw = question.difficulty?.toLowerCase();
  if (raw === 'easy' || raw === 'medium' || raw === 'difficult') {
    return raw;
  }
  const match = (question.context_summary || '').match(
    /\[Difficulty:\s*(easy|medium|moderate|difficult|hard)\]/i
  );
  if (match) {
    const parsed = match[1].toLowerCase();
    if (parsed === 'easy') return 'easy';
    if (parsed === 'difficult' || parsed === 'hard') return 'difficult';
    return 'medium';
  }
  return 'medium';
}

export function formatDifficultyLabel(diff: QuestionDifficultyLevel): string {
  if (diff === 'easy') return 'Easy';
  if (diff === 'difficult') return 'Difficult';
  return 'Medium';
}

export function difficultyBadgeClass(diff: QuestionDifficultyLevel): string {
  if (diff === 'easy') return 'pill-emerald';
  if (diff === 'difficult') return 'pill-rose';
  return 'pill-amber';
}

export function SuggestedQuestions({ questions, onPick, disabled }: { questions: string[]; onPick: (q: string) => void; disabled?: boolean }) {
  if (!questions.length) return null;
  return (
    <div>
      <p className="mb-2 text-sm text-muted">Try one of these:</p>
      <ul className="flex flex-wrap gap-2">
        {questions.map((q) => (
          <li key={q}>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onPick(q)}
              className="min-h-11 rounded-full border border-border px-3 py-2 text-left text-sm hover:border-primary hover:text-text disabled:opacity-50"
            >
              {q}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

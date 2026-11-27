export function BoloButton({ state, level, label, onPress, testId }: {
  state: "idle" | "listening" | "processing"; level: number; label: string; onPress: () => void; testId?: string;
}) {
  return (
    <button className={`bolo bolo-${state}`} onClick={onPress} disabled={state === "processing"} data-testid={testId}
      aria-pressed={state === "listening"} style={{ "--level": level.toFixed(3) } as React.CSSProperties}>
      <span className="bolo-ring" aria-hidden="true" />
      <span className="bolo-core" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="44" height="44"><path fill="currentColor" d="M12 15a3.5 3.5 0 0 0 3.5-3.5v-6a3.5 3.5 0 1 0-7 0v6A3.5 3.5 0 0 0 12 15Zm6-3.5a1 1 0 1 0-2 0 4 4 0 0 1-8 0 1 1 0 1 0-2 0 6 6 0 0 0 5 5.91V20H9a1 1 0 1 0 0 2h6a1 1 0 1 0 0-2h-2v-2.59a6 6 0 0 0 5-5.91Z"/></svg>
      </span>
      <span className="bolo-label">{label}</span>
    </button>
  );
}

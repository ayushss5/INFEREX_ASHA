import { MicIcon, StopIcon } from "../components/Icons";

export function BoloButton({ state, level, label, onPress, testId, size = "default" }: {
  state: "idle" | "listening" | "processing";
  level: number;
  label: string;
  onPress: () => void;
  testId?: string;
  size?: "hero" | "default";
}) {
  return (
    <div className={`bolo-wrap bolo-wrap-${size}`}>
      <button
        type="button"
        className={`bolo bolo-${state}`}
        onClick={onPress}
        disabled={state === "processing"}
        data-testid={testId}
        aria-pressed={state === "listening"}
        style={{ "--level": level.toFixed(3) } as React.CSSProperties}
      >
        <span className="bolo-halo" aria-hidden="true" />
        <span className="bolo-ring" aria-hidden="true" />
        <span className="bolo-core" aria-hidden="true">
          {state === "listening" ? <StopIcon size={32} /> : <MicIcon size={34} />}
        </span>
        <span className="bolo-label">{label}</span>
      </button>
    </div>
  );
}

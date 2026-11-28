import { useState } from "react";
import type { Next } from "../lib/types";
import { useI18n } from "../shared/i18n";

export function FallbackPicker({ next, onValue, onDontKnow, onYesNo, onPatientName }: {
  next: Next;
  onValue: (v: string | number) => void;
  onDontKnow: () => void;
  onYesNo: (label: string) => void;
  onPatientName?: (name: string) => void;
}) {
  const { t } = useI18n();
  const [digits, setDigits] = useState("");
  const [text, setText] = useState("");

  if (!next.path) {
    return (
      <div className="picker picker-choice editorial-surface" data-testid="picker">
        <div className="picker-choice-grid">
          {(next.choices ?? []).map((c) => (
            <button key={c} type="button" className="picker-big" onClick={() => onYesNo(c)}>
              {c}
            </button>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className={`picker picker-${next.picker} editorial-surface`} data-testid="picker">
      {next.picker === "number" && (
        <>
          <output className="picker-display" aria-live="polite">{digits || "—"}</output>
          <div className="keypad">
            {["1", "2", "3", "4", "5", "6", "7", "8", "9", "⌫", "0", "✓"].map((k) => (
              <button
                key={k}
                type="button"
                className={k === "✓" ? "key key-ok" : k === "⌫" ? "key key-del" : "key"}
                aria-label={k === "⌫" ? t("delete") : k === "✓" ? t("ok") : k}
                disabled={k === "✓" && !digits}
                onClick={() =>
                  k === "⌫"
                    ? setDigits(digits.slice(0, -1))
                    : k === "✓"
                      ? onValue(Number(digits))
                      : setDigits((digits + k).slice(0, 3))
                }
              >
                {k}
              </button>
            ))}
          </div>
        </>
      )}

      {next.picker === "choice" && (
        <div className="picker-choice-grid">
          {(next.choices ?? []).map((c) => (
            <button key={c} type="button" className="picker-big" onClick={() => onValue(c)}>
              {c}
            </button>
          ))}
        </div>
      )}

      {(next.picker === "text" || (next.path.endsWith("/relation") && onPatientName)) && (
        <form
          className="picker-text-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (text.trim()) (next.picker === "text" ? onValue : onPatientName)?.(text.trim());
          }}
        >
          <label className="field-group">
            <span className="field-group-label">
              {next.picker === "text" ? t("your_reply") : t("patient_picker_name", "Patient’s name")}
            </span>
            <input
              className="text-input picker-text"
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={60}
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={!text.trim()}>
            {t("ok")}
          </button>
        </form>
      )}

      <button type="button" className="picker-dontknow" onClick={onDontKnow}>
        {t("dont_know")}
      </button>
    </div>
  );
}

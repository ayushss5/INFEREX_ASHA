import { useState } from "react";
import { useI18n } from "../shared/i18n";

export function TypeInstead({ disabled, onSend, compact = false }: {
  disabled?: boolean;
  onSend: (text: string) => void;
  compact?: boolean;
}) {
  const { t, pack } = useI18n();
  const [text, setText] = useState("");

  return (
    <form
      className={`type-instead${compact ? " is-compact" : ""}`}
      onSubmit={(e) => {
        e.preventDefault();
        if (text.trim()) {
          onSend(text.trim());
          setText("");
        }
      }}
    >
      <label className="type-instead-field">
        <span className="type-label">{t("type_instead")}</span>
        <textarea
          lang={pack.code}
          dir={pack.dir}
          rows={compact ? 1 : 2}
          value={text}
          onChange={(e) => setText(e.target.value)}
          disabled={disabled}
          data-testid="type-input"
        />
      </label>
      <button type="submit" className="btn btn-primary type-send" disabled={disabled || !text.trim()} data-testid="type-send">
        {t("send")}
      </button>
    </form>
  );
}

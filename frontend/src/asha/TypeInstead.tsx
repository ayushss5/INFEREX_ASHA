import { useState } from "react";
import { useI18n } from "../shared/i18n";

export function TypeInstead({ disabled, onSend }: { disabled?: boolean; onSend: (text: string) => void }) {
  const { t, pack } = useI18n();
  const [text, setText] = useState("");
  return (
    <form className="type-instead" onSubmit={(e) => { e.preventDefault(); if (text.trim()) { onSend(text.trim()); setText(""); } }}>
      <label>
        <span className="type-label">{t("type_instead")}</span>
        <textarea lang={pack.code} dir={pack.dir} rows={2} value={text} onChange={(e) => setText(e.target.value)}
          disabled={disabled} data-testid="type-input" />
      </label>
      <button type="submit" disabled={disabled || !text.trim()} data-testid="type-send">{t("send")}</button>
    </form>
  );
}

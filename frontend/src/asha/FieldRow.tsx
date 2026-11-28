import { useEffect, useRef } from "react";
import type { Field } from "../lib/types";
import { useI18n } from "../shared/i18n";

export function FieldRow({ name, field, display, corrected, active }: {
  name: string;
  field: Field;
  display?: string;
  corrected?: boolean;
  active?: boolean;
}) {
  const { t } = useI18n();
  const rowRef = useRef<HTMLDivElement | null>(null);
  const shown = display ?? (field.value === null ? "" : String(field.value));

  useEffect(() => {
    if (active && rowRef.current && typeof rowRef.current.scrollIntoView === "function") {
      rowRef.current.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [active]);

  return (
    <div
      ref={rowRef}
      className={`field-row status-${field.status}${active ? " is-active" : ""}`}
      data-field={name}
      data-status={field.status}
    >
      <span className="field-label">{t(`field.${name}`)}</span>
      <span className="field-value">
        {shown || <span className="field-blank" aria-hidden="true" />}
      </span>
      <span className="field-mark">
        <span className="field-mark-icon" aria-hidden="true" />
        <span className="field-mark-text">{t(`status.${field.status}`)}</span>
        {corrected && <span className="field-corrected">{t("corrected_mark")}</span>}
      </span>
    </div>
  );
}

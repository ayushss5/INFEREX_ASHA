import { useEffect, useRef } from "react";
import { ShieldIcon, XIcon } from "../components/Icons";
import { StatusPill } from "../components/ui";
import type { VisitListItem } from "../lib/types";
import { uiCopy } from "../shared/copy";
import { useI18n } from "../shared/i18n";
import { Register } from "./Register";

const SOURCE_TAG: Record<string, string> = { scripted: "scripted_tag", typed: "typed_tag", live: "spoken_tag" };

/** Read-only visit detail drawer for an ASHA worker inspecting her own saved visits. */
export function VisitDetailSheet({ item, onClose }: { item: VisitListItem; onClose: () => void }) {
  const { t, pack } = useI18n();
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const v = item.visit;

  useEffect(() => {
    const previouslyFocused = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      previouslyFocused?.focus?.();
    };
  }, [onClose]);

  const when = v.confirmed_at
    ? new Date(v.confirmed_at).toLocaleString(pack.code === "en" ? "en-IN" : `${pack.code}-IN`, {
      dateStyle: "medium", timeStyle: "short",
    })
    : "";

  return (
    <div className="sheet-backdrop" role="presentation" onClick={onClose}>
      <aside
        className="sheet-panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="worker-visit-detail-title"
        data-testid="worker-visit-detail"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="sheet-head">
          <div>
            <h2 id="worker-visit-detail-title">{uiCopy(pack.code, "visit_detail_title")}</h2>
            <p className="sheet-meta">
              <span>{when}</span>
              <StatusPill tone={item.is_complete ? "sage" : "vermilion"}>
                {item.is_complete ? t("visit_complete") : t("visit_needs_check")}
              </StatusPill>
              {v.is_synthetic && <StatusPill tone="marigold">{t("demo_data")}</StatusPill>}
            </p>
          </div>
          <button
            ref={closeRef}
            type="button"
            className="btn btn-secondary btn-sm sheet-close"
            onClick={onClose}
            aria-label={uiCopy(pack.code, "visit_close")}
          >
            <XIcon size={18} />
          </button>
        </header>

        <div className="sheet-body">
          <p className="sheet-readonly-note">
            <ShieldIcon size={15} />
            <span>{uiCopy(pack.code, "visit_readonly_note")}</span>
          </p>

          <Register visit={v} title={t("today_register")} />

          <section className="sheet-section editorial-surface">
            <h3>{uiCopy(pack.code, "visit_corrections")}</h3>
            {v.history.length === 0 ? (
              <p className="sheet-muted">{uiCopy(pack.code, "visit_no_corrections")}</p>
            ) : (
              <ol className="sheet-history">
                {v.history.map((h, i) => {
                  const fieldKey = h.path.split("/").pop() ?? h.path;
                  return (
                    <li key={i}>
                      <strong>{t(`field.${fieldKey}`, fieldKey)}</strong>:{" "}
                      <span>{h.old ?? "—"}</span> → <span>{h.new ?? t("dont_know")}</span>
                    </li>
                  );
                })}
              </ol>
            )}
          </section>

          {v.transcript.length > 0 && (
            <section className="sheet-section editorial-surface">
              <h3>{t("transcript_title")}</h3>
              <ol className="sheet-transcript">
                {v.transcript.map((line, i) => {
                  const src = v.transcript_sources?.[i];
                  return (
                    <li key={i} className="line line-worker">
                      <span>{line}</span>
                      {src && <span className="line-source">{t(SOURCE_TAG[src] ?? src, src)}</span>}
                    </li>
                  );
                })}
              </ol>
            </section>
          )}
        </div>
      </aside>
    </div>
  );
}

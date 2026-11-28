import { memo } from "react";
import { uiCopy } from "../shared/copy";

/**
 * A. Transcribing: shown while POST /api/transcribe is actually running.
 * Subtle audio waveform + transcript skeleton matching the "We heard:" box height.
 */
export const TranscribingPanel = memo(function TranscribingPanel({ lang }: { lang: string }) {
  return (
    <div
      className="vp-panel vp-transcribing editorial-surface"
      role="status"
      aria-live="polite"
      data-testid="processing-transcribing"
    >
      <div className="vp-head">
        <span className="vp-waveform" aria-hidden="true">
          <span /><span /><span /><span /><span />
        </span>
        <span className="vp-label">{uiCopy(lang, "proc_transcribing")}</span>
      </div>
      <div className="vp-transcript-skeleton" aria-hidden="true">
        <div className="skeleton vp-skel-line is-long" />
        <div className="skeleton vp-skel-line is-med" />
        <div className="skeleton vp-skel-line is-short" />
      </div>
    </div>
  );
});

/**
 * B. Understanding: shown while POST /api/visit/start is extracting structured fields.
 * Paper-register skeleton placeholders mirror the real Register so layout never jumps.
 */
export const UnderstandingSkeleton = memo(function UnderstandingSkeleton({
  lang,
  registerTitle,
}: {
  lang: string;
  registerTitle: string;
}) {
  return (
    <section
      className="vp-register-skeleton register editorial-surface"
      role="status"
      aria-live="polite"
      aria-label={uiCopy(lang, "proc_understanding")}
      data-testid="processing-understanding"
    >
      <header className="register-head">
        <h2>{registerTitle}</h2>
        <span className="vp-status-tag">
          <span className="vp-dots" aria-hidden="true"><span /><span /><span /></span>
          <span>{uiCopy(lang, "proc_understanding")}</span>
        </span>
      </header>
      <div className="register-paper" aria-hidden="true">
        <div className="register-block">
          <div className="vp-skel-row">
            <span className="skeleton vp-skel-key" />
            <span className="skeleton vp-skel-val" />
            <span className="skeleton vp-skel-mark" />
          </div>
          <div className="vp-skel-row">
            <span className="skeleton vp-skel-key" />
            <span className="skeleton vp-skel-val is-narrow" />
            <span className="skeleton vp-skel-mark" />
          </div>
        </div>
        <div className="register-block register-entry">
          <div className="vp-skel-entry-head">
            <span className="entry-no">1</span>
            <span className="skeleton vp-skel-heading" />
          </div>
          <div className="vp-skel-row">
            <span className="skeleton vp-skel-key" />
            <span className="skeleton vp-skel-val" />
            <span className="skeleton vp-skel-mark" />
          </div>
          <div className="vp-skel-row">
            <span className="skeleton vp-skel-key" />
            <span className="skeleton vp-skel-val is-narrow" />
            <span className="skeleton vp-skel-mark" />
          </div>
        </div>
      </div>
    </section>
  );
});

/**
 * C. Preparing next question (or initial understanding prompt placeholder):
 * Subtle inline placeholder inside the prompt card so existing register content stays calm and stable.
 */
export const PromptProcessingPlaceholder = memo(function PromptProcessingPlaceholder({
  lang,
  mode,
}: {
  lang: string;
  mode: "transcribing" | "understanding" | "preparing" | "saving";
}) {
  const copyKey =
    mode === "transcribing" ? "proc_transcribing"
      : mode === "understanding" ? "proc_understanding"
        : mode === "saving" ? "proc_saving"
          : "proc_preparing_next";

  const testId =
    mode === "preparing" ? "processing-question"
      : mode === "saving" ? "processing-saving"
        : `processing-prompt-${mode}`;

  return (
    <div className={`vp-prompt-placeholder vp-mode-${mode}`} data-testid={testId}>
      <div className="vp-head">
        {mode === "transcribing" ? (
          <span className="vp-waveform" aria-hidden="true">
            <span /><span /><span /><span /><span />
          </span>
        ) : (
          <span className="vp-dots" aria-hidden="true"><span /><span /><span /></span>
        )}
        <p className="prompt vp-prompt-text" aria-live="polite" data-testid="prompt">
          {uiCopy(lang, copyKey)}
        </p>
      </div>
      {(mode === "preparing" || mode === "understanding") && (
        <div className="vp-question-skeleton" aria-hidden="true">
          <div className="skeleton vp-skel-line is-long" />
          <div className="skeleton vp-skel-line is-short" />
        </div>
      )}
    </div>
  );
});

import { useState } from "react";
import { Link } from "react-router-dom";
import { GlobeIcon, HeartPulseIcon, ShieldIcon } from "../components/Icons";
import type { AppMode } from "../lib/mode";
import type { LanguageInfo } from "../lib/types";

const LANG_SUBTITLE: Record<string, string> = {
  bn: "Bengali",
  hi: "Hindi",
  en: "Indian English",
};

export function LanguageSelect({ languages, mode = "live", onChoose }: {
  languages: LanguageInfo[]; mode?: AppMode; onChoose: (code: string, mode: AppMode) => void;
}) {
  const [demo, setDemo] = useState(mode === "demo");
  const available = languages.filter((l) => l.status === "available");
  const planned = languages.filter((l) => l.status === "planned");

  return (
    <div className={`lang-shell${demo ? " is-demo" : ""}`}>
      <header className="lang-topbar">
        <div className="lang-topbar-inner">
          <span className="brand-mark" aria-hidden="true">
            <HeartPulseIcon size={20} />
          </span>
          <span className="app-name" lang="en">Bolo ASHA</span>
        </div>
      </header>

      <main className="lang-select">
        <header className="lang-masthead">
          <p className="lang-eyebrow" lang="en">ASHA FIELD REGISTER</p>
          <h1 lang="en">Bolo ASHA</h1>
          <div className="stitch lang-stitch" aria-hidden="true" />
          <h2 className="lang-heading" lang="en">Choose your language</h2>
          <p className="lang-prompt">
            <span lang="bn">আপনার ভাষা বেছে নিন</span>
            <span className="lang-dot" aria-hidden="true">·</span>
            <span lang="hi">अपनी भाषा चुनिए</span>
            <span className="lang-dot" aria-hidden="true">·</span>
            <span lang="en">Select the language you want to use in the application.</span>
          </p>
        </header>

        {demo && (
          <div className="demo-choice" role="status" data-testid="demo-choice">
            <strong lang="en">Demo mode</strong>
            <span lang="en"> — sample lines and sample data; nothing you record counts as a real visit.</span>
          </div>
        )}

        <ul className="lang-options" aria-label="Available languages">
          {available.map((l) => (
            <li key={l.code}>
              <button
                type="button"
                className="lang-button"
                lang={l.code}
                dir={l.dir}
                onClick={() => onChoose(l.code, demo ? "demo" : "live")}
              >
                <span className="lang-card-left">
                  <span className="lang-globe" aria-hidden="true">
                    <GlobeIcon size={22} />
                  </span>
                  <span className="lang-card-sep" aria-hidden="true" />
                  <span className="lang-button-main">
                    <span className="lang-native">{l.name_native}</span>
                    <span className="lang-meta" lang="en">{LANG_SUBTITLE[l.code] ?? l.name_en}</span>
                  </span>
                </span>
                <span className="lang-radio" aria-hidden="true">
                  <span className="lang-radio-dot" />
                </span>
              </button>
            </li>
          ))}
        </ul>

        <div className="lang-mode-panel">
          <button
            type="button"
            className="btn btn-subtle btn-block demo-toggle"
            data-testid="demo-toggle"
            lang="en"
            onClick={() => setDemo(!demo)}
          >
            {demo ? "Back to recording real visits" : "Just looking? Try the demo with sample lines"}
          </button>
        </div>

        <details className="lang-planned">
          <summary lang="en">
            <GlobeIcon size={16} />
            <span>More languages are planned ({planned.length})</span>
          </summary>
          <ul>
            {planned.map((l) => (
              <li key={l.code} lang={l.code} dir={l.dir}>
                <span>{l.name_native}</span>{" "}
                <span className="lang-planned-en" lang="en">({l.name_en}) — planned</span>
              </li>
            ))}
          </ul>
        </details>

        <footer className="lang-foot" lang="en">
          <Link to="/supervisor" className="lang-supervisor-link">
            <ShieldIcon size={15} />
            <span>ANM Supervisor review</span>
          </Link>
        </footer>
      </main>
    </div>
  );
}

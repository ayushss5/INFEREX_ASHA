import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRightIcon, GlobeIcon, ShieldIcon } from "../components/Icons";
import type { AppMode } from "../lib/mode";
import type { LanguageInfo } from "../lib/types";

const SCRIPT_META: Record<string, string> = {
  hi: "Devanagari · हिन्दी",
  bn: "Bengali · বাংলা",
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
      <main className="lang-select">
        <header className="lang-masthead">
          <p className="lang-eyebrow" lang="en">ASHA Field Register</p>
          <h1 lang="en">Bolo ASHA</h1>
          <div className="stitch" aria-hidden="true" />
          <p className="lang-prompt">
            <span lang="hi">अपनी भाषा चुनिए</span>
            <span className="lang-dot" aria-hidden="true">·</span>
            <span lang="bn">আপনার ভাষা বেছে নিন</span>
            <span className="lang-dot" aria-hidden="true">·</span>
            <span lang="en">Choose your language</span>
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
                <span className="lang-button-main">
                  <span className="lang-native">{l.name_native}</span>
                  <span className="lang-meta" lang="en">{SCRIPT_META[l.code] ?? l.name_en}</span>
                </span>
                <span className="lang-button-end">
                  <span className="lang-en" lang="en">{l.name_en}</span>
                  <ChevronRightIcon size={20} className="lang-chevron" />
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

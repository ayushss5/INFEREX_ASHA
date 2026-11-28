import { useState } from "react";
import type { AppMode } from "../lib/mode";
import type { LanguageInfo } from "../lib/types";

export function LanguageSelect({ languages, mode = "live", onChoose }: {
  languages: LanguageInfo[]; mode?: AppMode; onChoose: (code: string, mode: AppMode) => void;
}) {
  const [demo, setDemo] = useState(mode === "demo");
  const available = languages.filter((l) => l.status === "available");
  const planned = languages.filter((l) => l.status === "planned");
  return (
    <main className={`lang-select${demo ? " is-demo" : ""}`}>
      <h1 lang="en">Bolo ASHA</h1>
      <p className="lang-prompt">
        <span lang="hi">अपनी भाषा चुनिए</span> · <span lang="bn">আপনার ভাষা বেছে নিন</span> · <span lang="en">Choose your language</span>
      </p>
      {demo && (
        <p className="demo-choice" role="status" data-testid="demo-choice">
          <strong lang="en">Demo mode</strong>{" "}
          <span lang="en">— sample lines and sample data; nothing you record counts as a real visit.</span>
        </p>
      )}
      <ul className="lang-options">
        {available.map((l) => (
          <li key={l.code}>
            <button className="lang-button" lang={l.code} dir={l.dir} onClick={() => onChoose(l.code, demo ? "demo" : "live")}>
              <span className="lang-native">{l.name_native}</span>
              <span className="lang-en" lang="en">{l.name_en}</span>
            </button>
          </li>
        ))}
      </ul>
      <button type="button" className="demo-toggle" data-testid="demo-toggle" lang="en" onClick={() => setDemo(!demo)}>
        {demo ? "Back to recording real visits" : "Just looking? Try the demo with sample lines"}
      </button>
      <details className="lang-planned">
        <summary lang="en">More languages are planned ({planned.length})</summary>
        <ul>
          {planned.map((l) => (
            <li key={l.code} lang={l.code} dir={l.dir}>{l.name_native} <span lang="en">({l.name_en}) — planned</span></li>
          ))}
        </ul>
      </details>
    </main>
  );
}

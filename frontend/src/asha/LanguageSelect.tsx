import type { LanguageInfo } from "../lib/types";

export function LanguageSelect({ languages, onChoose }: { languages: LanguageInfo[]; onChoose: (code: string) => void }) {
  const available = languages.filter((l) => l.status === "available");
  const planned = languages.filter((l) => l.status === "planned");
  return (
    <main className="lang-select">
      <h1 lang="en">Bolo ASHA</h1>
      <p className="lang-prompt">
        <span lang="hi">अपनी भाषा चुनिए</span> · <span lang="bn">আপনার ভাষা বেছে নিন</span> · <span lang="en">Choose your language</span>
      </p>
      <ul className="lang-options">
        {available.map((l) => (
          <li key={l.code}>
            <button className="lang-button" lang={l.code} dir={l.dir} onClick={() => onChoose(l.code)}>
              <span className="lang-native">{l.name_native}</span>
              <span className="lang-en" lang="en">{l.name_en}</span>
            </button>
          </li>
        ))}
      </ul>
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

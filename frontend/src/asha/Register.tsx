import type { Entry, EntryFieldName, Visit } from "../lib/types";
import { useI18n } from "../shared/i18n";
import { FieldRow } from "./FieldRow";

const SHOWN: Record<Entry["type"], EntryFieldName[]> = {
  sick_referral: ["person_name", "relation", "age_years", "symptoms", "duration_days", "referred_to"],
  vaccine_due: ["vaccine", "count"],
  vaccine_given: ["vaccine", "count"],
  home_visit: ["person_name"],
};

export function Register({ visit, activePath }: { visit: Visit; activePath?: string | null }) {
  const { t } = useI18n();
  const corrected = new Set(visit.history.filter((h) => h.source === "corrected").map((h) => h.path));
  const value = (path: string, name: string, v: string | number | null) =>
    name === "relation" && v ? t(`rel.${v}`, String(v)) : undefined;
  return (
    <section className="register" aria-label={t("today_register")}>
      <header className="register-head">
        <h2>{t("today_register")}</h2>
        {visit.is_synthetic && <span className="demo-tag">{t("demo_data")}</span>}
      </header>
      <div className="register-block">
        {(["village", "households_visited"] as const).map((name) => (
          <FieldRow key={name} name={name} field={visit[name]} corrected={corrected.has(name)} active={activePath === name} />
        ))}
      </div>
      {visit.entries.map((entry, i) => (
        <div className="register-block register-entry" key={entry.id} data-entry-type={entry.type}>
          <h3><span className="entry-no">{i + 1}</span> {t(`entry.${entry.type}`)}</h3>
          {SHOWN[entry.type].map((name) => {
            const path = `entries/${entry.id}/${name}`;
            return (
              <FieldRow key={name} name={name} field={entry[name]} display={value(path, name, entry[name].value)}
                corrected={corrected.has(path)} active={activePath === path} />
            );
          })}
        </div>
      ))}
    </section>
  );
}

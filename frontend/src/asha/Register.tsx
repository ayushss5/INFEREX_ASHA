import type { Entry, EntryFieldName, Visit } from "../lib/types";
import { useI18n } from "../shared/i18n";
import { formatDuration } from "../lib/duration";
import { FieldRow } from "./FieldRow";

const SHOWN: Record<Entry["type"], EntryFieldName[]> = {
  sick_referral: ["person_name", "relation", "patient_name", "age_years", "symptoms", "duration_days", "referred", "referred_to"],
  vaccine_due: ["vaccine", "count"],
  vaccine_given: ["vaccine", "count"],
  home_visit: ["person_name"],
  pregnancy: ["person_name", "relation", "age_years", "pregnancy_month", "anc_checkups", "symptoms", "referred_to"],
  newborn: ["person_name", "baby_age_days", "delivery_place", "breastfeeding", "symptoms", "referred_to"],
  child: ["person_name", "relation", "child_age_months", "immunization_up_to_date", "symptoms", "referred_to"],
};
// shown only when something was recorded for them: an empty optional row must not read as "missing"
const OPTIONAL: Partial<Record<Entry["type"], EntryFieldName[]>> = {
  sick_referral: ["patient_name"],
  pregnancy: ["relation", "age_years", "symptoms", "referred_to"],
  newborn: ["symptoms", "referred_to"],
  child: ["relation", "symptoms", "referred_to"],
};
const YES_NO = new Set<string>(["breastfeeding", "immunization_up_to_date", "referred", "illness_reported"]);
// "my mother Sita": the patient is named by their own name and relation, and there is no other named person to show
const unnamedReference = (entry: Entry, name: EntryFieldName) =>
  name === "person_name" && entry.person_name.value === null && (entry.patient_name?.value ?? null) !== null;

export function Register({ visit, activePath, title }: {
  visit: Visit;
  activePath?: string | null;
  title?: string;
}) {
  const { t, pack } = useI18n();
  const corrected = new Set(visit.history.filter((h) => h.source === "corrected").map((h) => h.path));
  const formatValue = (name: string, v: string | number | null) => {
    if (name === "relation" && v) return t(`rel.${v}`, String(v));
    if (name === "referred_to" && v === "No referral") return pack.prompts["referral.none"];
    if (name === "delivery_place" && v) return t(`choice.delivery_place.${v}`, String(v));
    if (YES_NO.has(name) && (v === "yes" || v === "no")) return t(v);
    if (name === "duration_days") return formatDuration(v, pack.prompts);   // her unit: "2 महीने", not 60 days
  };

  return (
    <section className="register editorial-surface" aria-label={title ?? t("today_register")}>
      <header className="register-head">
        <h2>{title ?? t("today_register")}</h2>
        {visit.is_synthetic && <span className="demo-tag">{t("demo_data")}</span>}
      </header>
      <div className="register-paper">
        <div className="register-block">
          {(["village", "households_visited"] as const).map((name) => (
            <FieldRow
              key={name}
              name={name}
              field={visit[name]}
              corrected={corrected.has(name)}
              active={activePath === name}
            />
          ))}
          {visit.illness_reported && <FieldRow name="illness_reported" field={visit.illness_reported}
            display={formatValue("illness_reported", visit.illness_reported.value)} />}
        </div>
        {(() => {
          let headingNumber = 0;
          return visit.entries.map((entry) => {
            const showHeading = entry.type !== "sick_referral";
            const entryNo = showHeading ? ++headingNumber : null;
            return (
              <div
                className={`register-block register-entry${showHeading ? "" : " is-headless"}`}
                key={entry.id}
                data-entry-type={entry.type}
              >
                {showHeading && (
                  <h3>
                    <span className="entry-no">{entryNo}</span>
                    <span>{t(`entry.${entry.type}`)}</span>
                  </h3>
                )}
                {SHOWN[entry.type]
                  .filter((name) => entry[name] && !unnamedReference(entry, name))
                  .filter((name) => !OPTIONAL[entry.type]?.includes(name) || entry[name].value !== null)
                  .map((name) => {
                    const path = `entries/${entry.id}/${name}`;
                    return (
                      <FieldRow
                        key={name}
                        name={name}
                        field={entry[name]}
                        display={formatValue(name, entry[name].value)}
                        corrected={corrected.has(path)}
                        active={activePath === path}
                      />
                    );
                  })}
              </div>
            );
          });
        })()}
      </div>
    </section>
  );
}

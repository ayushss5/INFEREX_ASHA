// The supervisor view is in English (ANM desktop review); record content stays in the language it was spoken in.
export const FIELD_LABEL: Record<string, string> = {
  village: "Village", households_visited: "Houses visited", person_name: "Name", relation: "Relation", age_years: "Age",
  vaccine: "Vaccine", count: "Children", symptoms: "Problem (as reported)", duration_days: "Days unwell", referred_to: "Referral",
  pregnancy_month: "Months pregnant", anc_checkups: "ANC check-ups", baby_age_days: "Baby's age (days)", delivery_place: "Born at",
  breastfeeding: "Breastfeeding", child_age_months: "Age (months)", immunization_up_to_date: "Vaccines up to date (MCP card)",
};
export const ENTRY_LABEL: Record<string, string> = {
  sick_referral: "Illness reported", vaccine_due: "Vaccine due", vaccine_given: "Vaccine given", home_visit: "Home visit",
  pregnancy: "Pregnancy (ANC)", newborn: "Newborn (HBNC/SSBSK)", child: "Young child (HBYC/SSBSK)",
};
export const STATUS_LABEL: Record<string, string> = { confirmed: "Confirmed", needs_check: "Check", missing: "Missing" };
export const SOURCE_LABEL: Record<string, string> = {
  extracted: "from speech", clarified: "answered a question", corrected: "corrected by worker", picker: "chosen on screen", seed: "seed data",
  said_unknown: "worker said she does not know",
};
export const LANG_LABEL: Record<string, string> = { hi: "Hindi", bn: "Bengali", en: "English" };

export function pathLabel(path: string, entries: { id: string; type: string }[]): string {
  const parts = path.split("/");
  if (parts.length === 1) return FIELD_LABEL[parts[0]] ?? parts[0];
  const i = entries.findIndex((e) => e.id === parts[1]);
  const entry = i >= 0 ? `#${i + 1} ${ENTRY_LABEL[entries[i].type]}` : "entry";
  return parts[2] ? `${entry} · ${FIELD_LABEL[parts[2]] ?? parts[2]}` : entry;
}

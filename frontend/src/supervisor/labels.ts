import { durationInEnglish } from "../lib/duration";
import type { EntryFieldName, EntryType } from "../lib/types";

// The supervisor view is in English (ANM desktop review); record content stays in the language it was spoken in.
export const FIELD_LABEL: Record<string, string> = {
  village: "Village",
  households_visited: "Houses visited",
  person_name: "Name",
  relation: "Relation",
  age_years: "Age",
  vaccine: "Vaccine",
  count: "Children",
  symptoms: "Problem (as reported)",
  duration_days: "Unwell for",
  referred_to: "Referral",
  pregnancy_month: "Months pregnant",
  anc_checkups: "ANC check-ups",
  baby_age_days: "Baby's age (days)",
  delivery_place: "Born at",
  breastfeeding: "Breastfeeding",
  child_age_months: "Age (months)",
  immunization_up_to_date: "Vaccines up to date (MCP card)",
  patient_name: "Patient's own name",
  referred: "Referred",
};

export const ENTRY_LABEL: Record<string, string> = {
  sick_referral: "Illness reported",
  vaccine_due: "Vaccine due",
  vaccine_given: "Vaccine given",
  home_visit: "Home visit",
  pregnancy: "Pregnancy (ANC)",
  newborn: "Newborn (HBNC/SSBSK)",
  child: "Young child (HBYC/SSBSK)",
};

export const STATUS_LABEL: Record<string, string> = {
  confirmed: "Confirmed",
  needs_check: "Check",
  missing: "Missing",
};

export const SOURCE_LABEL: Record<string, string> = {
  extracted: "from speech",
  clarified: "answered a question",
  corrected: "corrected by worker",
  picker: "chosen on screen",
  seed: "seed data",
  said_unknown: "worker said she does not know",
};

export const UTTERANCE_SOURCE_LABEL: Record<string, string> = {
  live: "Spoken",
  typed: "Typed",
  scripted: "Scripted",
  picker: "Selected",
};

export const LANG_LABEL: Record<string, string> = {
  hi: "Hindi",
  bn: "Bengali",
  en: "English",
};

export const RELATION_LABEL: Record<string, string> = {
  self: "Self (patient)",
  son: "Son",
  daughter: "Daughter",
  wife: "Wife",
  husband: "Husband",
  mother: "Mother",
  father: "Father",
  grandson: "Grandson",
  granddaughter: "Granddaughter",
  daughter_in_law: "Daughter-in-law",
  brother: "Brother",
  sister: "Sister",
};

export const CHOICE_LABEL: Record<string, Record<string, string>> = {
  delivery_place: { home: "Home", facility: "Health facility" },
  breastfeeding: { yes: "Yes", no: "No" },
  immunization_up_to_date: { yes: "Yes", no: "No" },
  referred: { yes: "Yes", no: "No" },
};

// Mirrors backend REQUIRED (schemas.py + programs.json) so missing programme fields are never hidden in supervisor detail.
export const REQUIRED_BY_TYPE: Record<EntryType, EntryFieldName[]> = {
  sick_referral: ["person_name", "relation", "symptoms", "duration_days", "referred", "referred_to", "age_years"],
  vaccine_due: ["vaccine", "count"],
  vaccine_given: ["vaccine", "count"],
  home_visit: [],
  pregnancy: ["person_name", "pregnancy_month", "anc_checkups"],
  newborn: ["person_name", "baby_age_days", "delivery_place", "breastfeeding"],
  child: ["person_name", "child_age_months", "immunization_up_to_date"],
};

export function formatSupervisorValue(field: string, value: string | number | null): string | number | null {
  if (value === null || value === undefined) return null;
  const str = String(value);
  if (field === "relation") return RELATION_LABEL[str] ?? str;
  if (field in CHOICE_LABEL) return CHOICE_LABEL[field][str] ?? str;
  if (field === "duration_days") return durationInEnglish(value);   // "3 days", or her unit: "2 months"
  return value;
}

export function pathLabel(path: string, entries: { id: string; type: string }[]): string {
  const parts = path.split("/");
  if (parts.length === 1) return FIELD_LABEL[parts[0]] ?? parts[0];
  const i = entries.findIndex((e) => e.id === parts[1]);
  const entry = i >= 0 ? `#${i + 1} ${ENTRY_LABEL[entries[i].type]}` : "entry";
  return parts[2] ? `${entry} · ${FIELD_LABEL[parts[2]] ?? parts[2]}` : entry;
}

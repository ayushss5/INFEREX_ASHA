// How long someone has been unwell, as the register shows it (mirrors backend/app/engine/answers.duration_text).
// The value is a whole number of days (days, weeks, "since yesterday"), as in every visit saved before 29 Nov 2026,
// or her own unit kept as a canonical string: "12 hours", "under 1 day", "2 months", "1.5 months", "2 months 3 days".
// The words come from the language pack's spoken templates, so the register says what the read-back said.

const PART = /(\d+(?:\.\d+)?) (hour|day|week|month|year)s?/g;
const HALVES: Record<string, string> = { "0.5": "duration.half.0", "1.5": "duration.half.1", "2.5": "duration.half.2" };

export const UNDER_A_DAY = "under 1 day";

function partText(quantity: number, unit: string, prompts: Record<string, string>): string | undefined {
  const single = quantity === 1 || quantity === 0.5 ? prompts[`duration.unit.${unit}.one`] : undefined;
  const template = single ?? prompts[`duration.unit.${unit}`];
  if (!template) return undefined;
  const half = prompts[HALVES[String(quantity)]];
  const number = Number.isInteger(quantity)
    ? String(quantity)
    : half ?? (prompts["duration.half.n"] ?? "{n}").replace("{n}", String(Math.floor(quantity)));
  return template.replace("{n}", number);
}

/** "3 days" / "3 दिन", "2 months" / "2 মাস", "under 1 day" / "आज से"; undefined when the value is not a duration. */
export function formatDuration(value: string | number | null | undefined, prompts: Record<string, string>): string | undefined {
  if (value === null || value === undefined) return undefined;
  if (typeof value === "number") return partText(value, "day", prompts);
  if (value === UNDER_A_DAY) return prompts["duration.today"]?.trim();
  const parts = [...value.matchAll(PART)];
  if (!parts.length || value.replace(PART, "").trim()) return undefined;
  const texts = parts.map(([, quantity, unit]) => partText(Number(quantity), unit, prompts));
  return texts.every((text) => text !== undefined) ? texts.join(prompts["duration.and"] ?? " ") : undefined;
}

/** The supervisor's English view: a day count gets its unit; a canonical duration is already English. */
export function durationInEnglish(value: string | number): string {
  return typeof value === "number" ? `${value} day${value === 1 ? "" : "s"}` : value;
}

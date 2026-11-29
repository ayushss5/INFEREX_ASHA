"""Deterministic readings of two kinds of answer: how long someone has been unwell, and whether she referred them.

Both are configured by the language pack (pack.lexicon) and never guess: a reply that does not say exactly one thing
gives None, and then the app asks again or lets Gemma read the reply. Validation uses the same functions to check that
a value is what her words say.

A duration keeps the unit she used. It is an int, an exact number of days, only for days and weeks ("three days",
"two weeks" = 14, "since yesterday" = 1), as in every record saved before. Anything else is a canonical string, never
converted: "12 hours", "under 1 day" (since this morning), "1 month", "1.5 months", "2 months 3 days", "2.5 years". A
month has no fixed number of days, so "two months" is never stored as 60.
"""

import re
from dataclasses import dataclass

from app.engine.rules import apply_self_corrections
from app.lang.normalize import normalize, occurrences
from app.lang.yesno import _segments, classify_short
from app.schemas import NO_REFERRAL, Entry, PatchOp

ALTERNATIVES = {"or", "या", "অথবা", "বা"}
UNITS = ("year", "month", "week", "day", "hour")   # largest first: a compound duration is said in this order
EXACT_DAYS = {"week": 7, "day": 1}                 # the only units with a fixed number of days
UNDER_A_DAY = "under 1 day"                        # "since this morning": it started today; the hours were not said
LIMITS = {"year": 100, "month": 120, "week": 104, "day": 365, "hour": 96}   # beyond these, a misheard number
CANONICAL = re.compile(r"(\d+(?:\.\d+)?) (hour|day|week|month|year)s?")


def _phrases(items, pack) -> list[list[str]]:
    return sorted((p for p in (normalize(x, pack).split() for x in items) if p), key=len, reverse=True)


@dataclass(frozen=True)
class Span:
    """A duration in the normalised words: tokens[start:end] say it; parts are ((2, "month"), (3, "day"))."""
    start: int
    end: int
    parts: tuple[tuple[float, str], ...]

    @property
    def value(self) -> int | str:
        return duration_value(self.parts)


def duration_value(parts) -> int | str:
    """((3, "day"),) → 3; ((2, "week"),) → 14; ((2, "month"),) → "2 months"; () → "under 1 day"."""
    if not parts:
        return UNDER_A_DAY
    if all(unit in EXACT_DAYS and float(q).is_integer() for q, unit in parts):
        return int(sum(q * EXACT_DAYS[unit] for q, unit in parts))
    return " ".join(f"{_number(q)} {unit}{'' if q == 1 else 's'}" for q, unit in parts)


def _number(q: float) -> str:
    return str(int(q)) if float(q).is_integer() else str(q)


def duration_parts(value) -> tuple[tuple[float, str], ...] | None:
    """The parts of a stored duration: an int is days; a canonical string is read back; anything else is None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return ((value, "day"),)
    if value == UNDER_A_DAY:
        return ()
    parts = [(float(q) if "." in q else int(q), unit) for q, unit in CANONICAL.findall(str(value))]
    if not parts or CANONICAL.sub("", str(value)).strip():
        return None
    return tuple(parts)


def duration_label(value) -> str:
    """The canonical English form, for exports: 3 → "3 days", 1 → "1 day", "2 months" → "2 months"."""
    parts = duration_parts(value)
    if parts is None:
        return "" if value is None else str(value)
    if not parts:
        return UNDER_A_DAY
    return " ".join(f"{_number(q)} {unit}{'' if q == 1 else 's'}" for q, unit in parts)


def duration_text(value, pack) -> str:
    """The duration in the worker's language, as the read-back says it: "3 days", "डेढ़ महीने", "2 মাস 3 দিন",
    "since today". Without the "for" / "से" / "ধরে" around it (planner.readback adds it)."""
    parts = duration_parts(value)
    if parts is None:
        return "" if value is None else str(value)
    prompts = pack.prompts
    if not parts:
        return prompts["duration.today"].strip()
    return prompts["duration.and"].join(_part_text(q, unit, prompts) for q, unit in parts)


def _part_text(q: float, unit: str, prompts: dict) -> str:
    if float(q).is_integer():
        number = str(int(q))
    else:
        halves = {0.5: "duration.half.0", 1.5: "duration.half.1", 2.5: "duration.half.2"}
        number = prompts[halves[q]] if q in halves else prompts["duration.half.n"].format(n=int(q))
    key = f"duration.unit.{unit}.one"
    return prompts[key if q in (1, 0.5) and key in prompts else f"duration.unit.{unit}"].format(n=number)


class _Words:
    """The pack's duration vocabulary, normalised once per call."""

    def __init__(self, pack):
        lex = pack.lexicon
        norm = lambda text: normalize(text, pack).split()   # noqa: E731
        self.units = {t[0]: unit for word, unit in lex.time_units.items() if len(t := norm(word)) == 1 and unit in UNITS}
        for word, days in lex.duration_units.items():           # the day and week words of older packs
            if len(t := norm(word)) == 1 and days in (1, 7):
                self.units.setdefault(t[0], "day" if days == 1 else "week")
        self.relative = sorted(((norm(k), days) for k, days in lex.duration_phrases.items()), key=lambda p: -len(p[0]))
        self.today = _phrases(lex.duration_today, pack)
        self.fractions = sorted(((norm(k), q) for k, q in lex.duration_fractions.items()), key=lambda p: -len(p[0]))
        self.half_before = {t for w in lex.duration_half_before for t in norm(w)}
        self.half_after = _phrases(lex.duration_half_after, pack)
        self.one = {t for w in lex.duration_one for t in norm(w)}
        self.joiners = {t for w in lex.duration_joiners for t in norm(w)}
        self.age_before = {t for w in lex.age_markers.get("before", []) for t in norm(w)}
        self.age_after = {t for w in lex.age_markers.get("after", []) for t in norm(w)}


def _starts(tokens: list[str], at: int, phrase: list[str]) -> bool:
    return bool(phrase) and tokens[at:at + len(phrase)] == phrase


def _quantity_unit(tokens: list[str], i: int, w: _Words):
    """A quantity and a unit starting at i: "3 days", "डेढ़ महीने", "साढ़े 3 महीने", "1 and a half months", "a year and
    a half". (end, parts) for a duration, (end, None) for an age ("20 years old", "उम्र 20 साल"), else None."""
    j, quantity = i, None
    for phrase, q in w.fractions:
        if _starts(tokens, j, phrase):
            quantity, j = q, j + len(phrase)
            break
    if quantity is None:
        if tokens[j] in w.half_before and j + 1 < len(tokens) and tokens[j + 1].isdigit():
            quantity, j = int(tokens[j + 1]) + 0.5, j + 2
        elif tokens[j].isdigit():
            quantity, j = int(tokens[j]), j + 1
        elif tokens[j] in w.one:
            quantity, j = 1, j + 1
        else:
            return None
        for phrase in w.half_after:                     # "one and a half months"
            if float(quantity).is_integer() and _starts(tokens, j, phrase):
                quantity, j = quantity + 0.5, j + len(phrase)
                break
    if j >= len(tokens) or tokens[j] not in w.units:
        return None
    unit, j = w.units[tokens[j]], j + 1
    for phrase in w.half_after:                         # "a year and a half"
        if float(quantity).is_integer() and _starts(tokens, j, phrase):
            quantity, j = quantity + 0.5, j + len(phrase)
            break
    if unit in ("year", "month") and (w.age_before.intersection(tokens[max(0, i - 2):i])
                                      or (j < len(tokens) and tokens[j] in w.age_after)):
        return j, None                                  # an age: "20 years old", "20 साल का", "বয়স 20 বছর"
    if not 0 < quantity <= LIMITS[unit]:
        return None
    return j, ((quantity, unit),)


def _relative(days: int) -> tuple[tuple[float, str], ...]:
    return ((days // 7, "week"),) if days % 7 == 0 else ((days, "day"),)


def duration_spans(tokens: list[str], pack) -> list[Span]:
    """Each duration in the normalised words, a compound one ("2 months and 3 days", "দুই মাস তিন দিন") as one span."""
    w = _Words(pack)
    found, i = [], 0
    while i < len(tokens):
        if today := next((p for p in w.today if _starts(tokens, i, p)), None):
            found.append(Span(i, i + len(today), ()))
            i += len(today)
            continue
        if relative := next(((p, days) for p, days in w.relative if _starts(tokens, i, p)), None):
            found.append(Span(i, i + len(relative[0]), _relative(relative[1])))
            i += len(relative[0])
            continue
        hit = _quantity_unit(tokens, i, w)
        if hit is None:
            i += 1
            continue
        end, parts = hit
        if parts is not None:
            found.append(Span(i, end, parts))
        i = end
    spans: list[Span] = []
    for span in found:
        last = spans[-1] if spans else None
        if (last and last.parts and span.parts and all(t in w.joiners for t in tokens[last.end:span.start])
                and UNITS.index(last.parts[-1][1]) < UNITS.index(span.parts[0][1])):
            spans[-1] = Span(last.start, span.end, last.parts + span.parts)
        else:
            spans.append(span)
    return spans


def _ambiguous(tokens: list[str], spans: list[Span]) -> bool:
    """Two numbers for one duration: "2 or 3 days", "दो-तीन दिन" (normalised to "2 3 दिन")."""
    for span in spans:
        before = tokens[:span.start]
        if before and before[-1].isdigit():
            return True
        if len(before) >= 2 and before[-1] in ALTERNATIVES and before[-2].isdigit():
            return True
    return False


def duration_answer(text: str, pack) -> int | str | None:
    """The duration, when the reply is only a duration ("Three days.", "Two months.", "डेढ़ महीने से", "আজ সকাল থেকে"),
    with at most the pack's surrounding words ("for", "से", "ধরে") and hedges (validation then asks her to be sure).
    Else None: no unit ("five"), vague ("a few days"), two numbers ("two or three weeks"), or anything else."""
    if text.rstrip().endswith("?"):
        return None
    tokens = apply_self_corrections(normalize(text, pack), pack).split()
    spans = duration_spans(tokens, pack)
    if len(spans) != 1 or _ambiguous(tokens, spans):
        return None
    span = spans[0]
    if not all(_only_around_words(part, pack) for part in (tokens[:span.start], tokens[span.end:])):
        return None
    return span.value


def _only_around_words(tokens: list[str], pack) -> bool:
    """Only words that may surround a duration answer: "for", "since", "से", "ধরে", fillers, and hedges as whole
    phrases ("not sure", "पक्का नहीं"), so a stray "not" / "नहीं" ("Not two months", "दो महीने नहीं") is not one."""
    lex = pack.lexicon
    hedges = _phrases(lex.hedges + lex.number_hedges, pack)
    single = set(normalize(" ".join(lex.duration_words + lex.fillers + lex.duration_joiners), pack).split())
    i = 0
    while i < len(tokens):
        if phrase := next((p for p in hedges if _starts(tokens, i, p)), None):
            i += len(phrase)
        elif tokens[i] in single:
            i += 1
        else:
            return False
    return True


def duration_in(text: str, pack) -> int | str | None:
    """The one duration a quote states ("fever for four days" → 4, "since yesterday" → 1, "two months" → "2 months"),
    or None when it states none, two different ones, or an ambiguous one. An age in years is not a duration."""
    tokens = apply_self_corrections(normalize(text, pack), pack).split()
    spans = duration_spans(tokens, pack)
    values = {span.value for span in spans}
    if len(values) != 1 or _ambiguous(tokens, spans):
        return None
    return values.pop()


def other_time_unit(text: str, pack) -> bool:
    """The quote counts months or years, not days."""
    units = set(normalize(" ".join(pack.lexicon.duration_other_units), pack).split())
    return bool(units.intersection(normalize(text, pack).split()))


def _spans(tokens: list[str], phrases: list[list[str]], pack) -> list[tuple[int, int]]:
    return [(i, i + len(p)) for p in phrases for i in occurrences(tokens, p, pack)]


def facility_in(text: str, pack) -> str | None:
    """The one facility from the pack's list that a reply names ("पी एच सी" → PHC, "জেলা হাসপাতালে" → জেলা হাসপাতাল).
    None when it names none, or two."""
    tokens = normalize(text, pack).split()
    spans = []
    for choice in pack.lexicon.choices.get("referred_to", []):
        phrase = normalize(choice, pack).split()
        spans += [(i, i + len(phrase), choice) for i in occurrences(tokens, phrase, pack)] if phrase else []
    # a name inside a longer one counts once: "District hospital", not also "hospital"
    names = {c for s, e, c in spans if not any(s2 <= s and e <= e2 and (s2, e2) != (s, e) for s2, e2, _ in spans)}
    return names.pop() if len(names) == 1 else None


def referral_status(text: str, pack) -> str | None:
    """"yes" or "no" when her words say whether she referred the patient, else None.

    No: a plain no, or a negated referral ("No, I did not refer him", "रेफ़र नहीं किया", "রেফার করিনি", "No referral").
    Yes: a plain yes, a referral in the past tense ("I referred him", "भेज दिया"), or a facility ("PHC", "the district
    hospital"). Both at once ("No, to the CHC") or neither ("I will refer him") is not an answer: None."""
    reply = classify_short(text, pack)
    if reply in ("yes", "no"):
        return reply
    if reply == "dont_know":
        return None
    lex = pack.lexicon
    tokens = normalize(text, pack).split()
    negated = _spans(tokens, _phrases(lex.referral_no + [pack.prompts.get("referral.none", "")], pack), pack)
    rest = [t for i, t in enumerate(tokens) if not any(s <= i < e for s, e in negated)]
    labels = _segments(rest, {"yes": {tuple(p) for p in _phrases(lex.yes, pack)},
                              "no": {tuple(p) for p in _phrases(lex.no, pack)}})
    negative = bool(negated) or "no" in labels
    positive = ("yes" in labels or bool(_spans(rest, _phrases(lex.referral_yes, pack), pack))
                or bool(_spans(rest, _phrases(lex.facility_words, pack), pack)) or facility_in(" ".join(rest), pack) is not None)
    if negative != positive:
        return "no" if negative else "yes"
    return None


def _set(entry: Entry, field: str, value, text: str) -> PatchOp:
    return PatchOp(op="set", path=f"entries/{entry.id}/{field}", value=value, evidence=text)


def referral_answer(entry: Entry, text: str, pack) -> list[PatchOp] | None:
    """Her answer to "did you refer {who} to a health facility?": no (then there is no destination to ask about), or
    yes, with the facility when she names one from the list ("Yes, to the CHC"). None when it says neither."""
    status = referral_status(text, pack)
    if status == "no":
        return [_set(entry, "referred", "no", text), _set(entry, "referred_to", NO_REFERRAL, text)]
    if status == "yes":
        place = facility_in(text, pack)
        return [_set(entry, "referred", "yes", text)] + ([_set(entry, "referred_to", place, text)] if place else [])
    return None


def destination_answer(entry: Entry, text: str, pack) -> list[PatchOp] | None:
    """Her answer to "where did you refer {who}?": a facility from the list ("PHC.", "जिला अस्पताल"), or that she did
    not refer them after all. Any other place is left to Gemma, whose answer validation checks against her words."""
    status = referral_status(text, pack)
    if status == "no":
        return [_set(entry, "referred", "no", text), _set(entry, "referred_to", NO_REFERRAL, text)]
    place = facility_in(text, pack)
    if status == "yes" and place:
        return [_set(entry, "referred_to", place, text), _set(entry, "referred", "yes", text)]
    return None

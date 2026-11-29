"""How a reply to the read-back ("Is everything correct?") answers it, decided without a model.

The read-back is the last check before a health record is saved, so the reply is read as a whole and in that
context, never from one word: "Yes, but the age is wrong" contains "yes" and is not a confirmation.

Every word must belong to the pack's confirmation vocabulary (languages/<code>/lexicon.json): yes and positive words
("correct", "सही", "ঠিক"), save requests, no and mistake words ("wrong", "गलती", "ভুল"), negations, contrasts ("but",
"लेकिन", "কিন্তু"), hedges and "don't know", words naming a part of the record ("age", "नाम", "বয়স"), and neutral words
around them ("it is", "everything", "सारी जानकारी", "সব তথ্য").

- confirm: only positive signals ("Yes, it is correct.", "हाँ, सब सही है।", "হ্যাঁ, সব ঠিক আছে।").
- deny: a mistake, a negated positive word, an exception, or a plain no ("There is a mistake.", "सही नहीं है",
  "হ্যাঁ, কিন্তু নামটা ভুল।"). The app asks what to change.
- unclear: unsure, a question, a contradiction ("No, it is correct."), a double negative, or one part confirmed
  ("the age is correct"). The app asks for a plain yes or no again. Never a save.
- None: any other word (a number, a name, a new value). The reply is a correction, for the correction handlers and
  then Gemma, as before.

A confirm here is only the worker's answer: the save still needs the signed token of the read-back she answered
(engine/confirmation.py), so a yes to an older read-back confirms nothing.
"""

from typing import Literal

from app.engine.identity import NEGATIONS
from app.lang.normalize import normalize

ReadbackReply = Literal["confirm", "deny", "unclear"]

# When phrases of the same length match, the first label wins: doubt or a mistake outweighs a positive word.
PRIORITY = ("unsure", "bad", "good", "save", "yes", "no", "neg", "but", "field", "frame")
POSITIVE = {"yes", "good", "save"}


def _table(phrases, pack) -> set[tuple[str, ...]]:
    return {tuple(tokens) for tokens in (normalize(p, pack).split() for p in phrases) if tokens}


def _tables(pack) -> dict[str, set[tuple[str, ...]]]:
    lex = pack.lexicon
    return {
        "unsure": _table(lex.hedges + lex.dont_know + lex.confirm_unsure, pack),
        "bad": _table(lex.mistake_words, pack),
        "good": _table(lex.confirm_words, pack),
        "save": _table(lex.save_words, pack),
        "yes": _table(lex.yes, pack),
        "no": _table(lex.no, pack),
        "neg": _table(sorted(NEGATIONS) + lex.negation_words, pack),
        "but": _table(lex.contrast_words, pack),
        "field": _table(list(lex.field_keywords) + lex.record_words, pack),
        "frame": _table(lex.confirm_frame + lex.fillers + lex.correction_markers, pack),
    }


def _base_word(token: str, pack) -> str | None:
    """"নামটা" → "নাম", "বয়সটা" → "বয়স": a classifier or case ending on a word naming a part of the record."""
    for suffix in sorted(pack.lexicon.number_suffixes + pack.lexicon.case_suffixes, key=len, reverse=True):
        suffix = normalize(suffix, pack)
        if suffix and token.endswith(suffix) and len(token) > len(suffix):
            return token[: -len(suffix)]
    return None


def _segments(tokens: list[str], tables: dict, pack) -> list[tuple[str, tuple[str, ...]]] | None:
    """Greedy longest-match labelling. None as soon as a word is outside the vocabulary, or is a number on its own."""
    longest = max(len(p) for t in tables.values() for p in t)
    out, i = [], 0
    while i < len(tokens):
        for size in range(min(longest, len(tokens) - i), 0, -1):
            chunk = tuple(tokens[i : i + size])
            if size == 1 and chunk[0].isdigit():
                return None   # "No, nine houses": a value ("নয়" is also normalised to 9; plain "নয়" is classify_short's)
            label = next((name for name in PRIORITY if chunk in tables[name]), None)
            if label:
                out.append((label, chunk))
                i += size
                break
        else:
            base = _base_word(tokens[i], pack)
            label = next((name for name in ("field", "frame") if base and (base,) in tables[name]), None)
            if not label:
                return None
            out.append((label, (tokens[i],)))
            i += 1
    return out


def readback_reply(text: str, pack) -> ReadbackReply | None:
    if not normalize(text, pack):
        return "unclear"
    if text.strip().rstrip("…. ").endswith("?"):
        return "unclear"   # "Did I say yes?", "Correct?": a question is never a confirmation
    tables = _tables(pack)
    segments = _segments(normalize(text, pack).split(), tables, pack)
    if segments is None:
        return None
    labels = [label for label, _ in segments]
    if "unsure" in labels:
        return "unclear"   # "Maybe everything is correct.", "मुझे लगता है सही है", "মনে হয় ঠিক আছে"
    tags = {normalize(t, pack) for t in pack.lexicon.tag_particles}
    if len(segments) >= 2 and segments[-1][1] in {(t,) for t in tags} and labels[-2] in POSITIVE:
        return "unclear"   # a tag question without its question mark: "सही है ना", "সব ঠিক আছে না"
    # Reply words at the start ("No, …", "नहीं, …", "না, …") answer the question; later ones negate a word before
    # them ("सही नहीं", "Correct, no") or, after a bare yes, contradict it ("Yes, no").
    start = 0
    while start < len(labels) and labels[start] == "frame":
        start += 1
    leading_no = start < len(labels) and labels[start] == "no"
    while start < len(labels) and labels[start] in ("no", "frame"):
        start += 1
    rest = []
    for j, (label, chunk) in enumerate(segments[start:] if leading_no else segments, start if leading_no else 0):
        if label == "no":
            negates = len(chunk) == 1 and chunk in tables["neg"]
            label = ("neg" if j > 0 and labels[j - 1] == "good" else "no") if negates else "bad"   # "not right"
        rest.append(label)
    has = set(rest)
    positive = bool(has & POSITIVE)
    if "bad" in has and "neg" in has:
        return "unclear"   # "It is not wrong", "कुछ गलत नहीं है": a double negative is not a plain yes
    if "but" in has or "bad" in has:
        return "deny"      # "Yes, but the age is wrong", "नाम छोड़कर सब सही है", "There is a mistake"
    if "neg" in has:
        return "deny" if positive else "unclear"   # "Not correct", "सही नहीं है", "Don't save it"
    if leading_no:
        return "unclear" if positive else "deny"   # "No, it is correct" contradicts itself; "No." denies
    if "no" in has:
        return "unclear"   # "Yes, no."
    if positive:
        return "unclear" if "field" in has else "confirm"   # "Yes, the age is correct" says nothing of the rest
    return "unclear"


def nothing_to_change(text: str, pack) -> bool:
    """After "What should I change?": she says nothing needs changing ("No.", "No, nothing.", "कुछ नहीं", "না, কিছু না",
    "Yes, everything is correct."). The app then reads the record back again, so the save still needs a yes to a
    fresh read-back. A value ("No, the age is 31") or a doubt is not this: False. Neither is "nothing" followed by
    more words: in "Nothing is correct" they are its predicate, so "Nothing, everything is correct" is asked again."""
    if text.strip().rstrip("…. ").endswith("?"):
        return False
    lex = pack.lexicon
    tokens = normalize(text, pack).split()
    skip = {words[0] for words in (normalize(w, pack).split() for w in lex.fillers + lex.no) if len(words) == 1}
    had_no = False
    while tokens and tokens[0] in skip:
        had_no |= (tokens.pop(0),) in _table(lex.no, pack)
    if not tokens:
        return had_no                                     # "No." / "নাহ": nothing to change
    fillers = {normalize(f, pack) for f in lex.fillers}
    while tokens and tokens[-1] in fillers:
        tokens.pop()
    if tuple(tokens) in _table(lex.no_change, pack):
        return True                                       # "Nothing.", "कुछ नहीं", "কিছু বদলাতে হবে না"
    return readback_reply(" ".join(tokens), pack) == "confirm"   # "Yes, everything is correct", "সব ঠিক আছে"

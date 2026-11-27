"""Local, language-configured classification of short replies (no model needed).

Only an utterance made up entirely of yes-phrases (or no-phrases) is a plain yes/no.
"हाँ, लेकिन उम्र आठ साल है" starts with yes but carries content → "other" (handled as a correction).
"""

from typing import Literal

from app.lang.normalize import normalize

ShortReply = Literal["yes", "no", "dont_know", "unclear", "other"]


def _phrase_set(phrases: list[str], pack) -> set[tuple[str, ...]]:
    return {tuple(normalize(p, pack).split()) for p in phrases if normalize(p, pack)}


def _segments(tokens: list[str], tables: dict[str, set[tuple[str, ...]]]) -> list[str]:
    """Greedy longest-match labelling of tokens as yes / no / other."""
    longest = max((len(p) for t in tables.values() for p in t), default=1)
    labels, i = [], 0
    while i < len(tokens):
        for size in range(min(longest, len(tokens) - i), 0, -1):
            chunk = tuple(tokens[i : i + size])
            label = next((name for name, table in tables.items() if chunk in table), None)
            if label:
                labels.append(label)
                i += size
                break
        else:
            labels.append("other")
            i += 1
    return labels


def classify_short(text: str, pack) -> ShortReply:
    if text.strip().rstrip("…. ").endswith("?"):
        return "unclear"
    lex = pack.lexicon
    tokens = normalize(text, pack).split()
    fillers = {normalize(f, pack) for f in lex.fillers}
    while tokens and tokens[0] in fillers:
        tokens.pop(0)
    while tokens and tokens[-1] in fillers:
        tokens.pop()
    if not tokens:
        return "unclear"
    if tuple(tokens) in _phrase_set(lex.dont_know, pack):
        return "dont_know"

    labels = _segments(tokens, {"yes": _phrase_set(lex.yes, pack), "no": _phrase_set(lex.no, pack)})
    kinds = set(labels)
    if "other" in kinds:
        if kinds & {"yes", "no"}:
            return "other"
        return "other" if labels.count("other") >= 2 else "unclear"
    if kinds == {"yes"}:
        return "yes"
    if kinds == {"no"}:
        return "no"
    return "unclear"

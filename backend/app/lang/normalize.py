"""Language-aware text normalisation: the common ground for rules, validators and evidence checks.

normalize() is deterministic and idempotent: NFC, Latin casefold, punctuation → space, native digits → ASCII,
then phrase-level replacement of number words and term variants from the pack's lexicon (longest match first).
"""

import re
import unicodedata
from functools import lru_cache

_SPACE = re.compile(r"\s+")
_INT = re.compile(r"(?<!\S)(\d+)(?!\S)")
_KEEP_INSIDE = {"'", "’"}  # hyphens split tokens: "সি-তে" → "সি তে", "उप-केंद्र" → "उप केंद्र"


def _strip_punct(text: str) -> str:
    out = []
    for i, ch in enumerate(text):
        cat = unicodedata.category(ch)
        if cat.startswith(("P", "S")):
            between_letters = (
                ch in _KEEP_INSIDE and 0 < i < len(text) - 1 and text[i - 1].isalpha() and text[i + 1].isalpha()
            )
            out.append(ch if between_letters else " ")
        elif cat == "Nd":
            out.append(str(unicodedata.digit(ch)))
        else:
            out.append(ch)
    return "".join(out)


def _base(text: str) -> str:
    text = unicodedata.normalize("NFC", text).casefold().replace("’", "'")
    return _SPACE.sub(" ", _strip_punct(text)).strip()


@lru_cache(maxsize=32)
def _phrases(pack_code: str, items: tuple[tuple[str, str], ...]) -> tuple[dict[tuple[str, ...], str], int]:
    table = {tuple(_base(k).split()): v for k, v in items if _base(k)}
    return table, max((len(k) for k in table), default=1)


def _replace_phrases(tokens: list[str], table: dict[tuple[str, ...], str], longest: int) -> list[str]:
    out, i = [], 0
    while i < len(tokens):
        for size in range(min(longest, len(tokens) - i), 0, -1):
            key = tuple(tokens[i : i + size])
            if key in table:
                out.append(table[key])
                i += size
                break
        else:
            out.append(tokens[i])
            i += 1
    return out


def _pack_table(pack) -> tuple[dict[tuple[str, ...], str], int]:
    lex = pack.lexicon
    items = tuple(sorted({**{k: str(v) for k, v in lex.number_words.items()}, **lex.term_variants}.items()))
    return _phrases(pack.code, items)


@lru_cache(maxsize=32)
def _suffix_data(pack_code: str, words: tuple[tuple[str, int], ...], suffixes: tuple[str, ...]):
    return {_base(k): v for k, v in words}, sorted({_base(s) for s in suffixes if _base(s)}, key=len, reverse=True)


def _strip_number_suffix(token: str, pack) -> str:
    lex = pack.lexicon
    if not lex.number_suffixes:
        return token
    words, suffixes = _suffix_data(pack.code, tuple(sorted(lex.number_words.items())), tuple(lex.number_suffixes))
    if token in words:
        return token
    for suffix in suffixes:
        base = token[: -len(suffix)]
        if token.endswith(suffix) and base and (base.isdigit() or base in words):
            return str(words.get(base, base))
    return token


def normalize(text: str, pack) -> str:
    table, longest = _pack_table(pack)
    tokens = [_strip_number_suffix(t, pack) for t in _base(text).split()]
    return " ".join(_replace_phrases(tokens, table, longest))


def parse_int(text: str, pack) -> int | None:
    match = _INT.search(normalize(text, pack))
    return int(match.group(1)) if match else None


def occurrences(haystack: list[str], needle: list[str], pack) -> list[int]:
    """Start positions of the needle in the haystack, both already normalised into tokens. In languages with case
    endings (pack.lexicon.case_suffixes), the last needle token may carry one configured ending."""
    n, h = needle, haystack
    if not n:
        return []
    endings = [""] + [unicodedata.normalize("NFC", s).casefold() for s in pack.lexicon.case_suffixes]
    return [i for i in range(len(h) - len(n) + 1)
            if h[i : i + len(n) - 1] == n[:-1] and any(h[i + len(n) - 1] == n[-1] + e for e in endings)]


def contains(haystack: str, needle: str, pack) -> bool:
    """Token-aware containment: "রহিম ভাই" is found in "রহিম ভাইয়ের" (a case ending on the last token)."""
    return bool(occurrences(normalize(haystack, pack).split(), normalize(needle, pack).split(), pack))

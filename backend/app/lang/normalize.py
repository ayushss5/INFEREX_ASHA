"""Language-aware text normalisation: the common ground for rules, validators and evidence checks.

normalize() is deterministic and idempotent: NFC, Latin casefold, punctuation → space, native digits → ASCII,
then phrase-level replacement of number words and term variants from the pack's lexicon (longest match first).
"""

import re
import unicodedata
from functools import lru_cache

_SPACE = re.compile(r"\s+")
_INT = re.compile(r"(?<!\S)(\d+)(?!\S)")
_KEEP_INSIDE = {"-", "'", "’"}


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
    text = unicodedata.normalize("NFC", text).casefold()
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


def normalize(text: str, pack) -> str:
    table, longest = _pack_table(pack)
    return " ".join(_replace_phrases(_base(text).split(), table, longest))


def parse_int(text: str, pack) -> int | None:
    match = _INT.search(normalize(text, pack))
    return int(match.group(1)) if match else None


def contains(haystack: str, needle: str, pack) -> bool:
    n = normalize(needle, pack)
    return bool(n) and f" {n} " in f" {normalize(haystack, pack)} "

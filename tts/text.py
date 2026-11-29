"""Text preparation for AI4Bharat Indic-TTS: sentence splitting and normalisation into what each model can say.

The FastPitch models read characters, not phonemes, and only the characters they were trained on (the
`characters` list in each checkpoint's config.json). The Hindi model has no Latin letters and no digits except
"2" and "8"; the Bengali model has no Latin letters either. Anything outside the vocabulary would be dropped by
the tokenizer, so "PHC" or "12" would simply go missing. This module therefore:

- splits text into sentences on । ॥ ? ! and "." (not inside numbers such as 2.5),
- spells digits as words: Hindi and Bengali with AI4Bharat's indic-numtowords, English with num2words (en_IN),
- spells Latin acronyms letter by letter in the sentence's own script (PHC -> पी एच सी / পিএইচসি, and for English
  "pee ech see" from Indic-TTS's own inference/src/utils/alphabet2phone.json),
- transliterates other Latin words inside Hindi/Bengali with simple phonetic rules (a fallback, not IndicXlit),
- maps symbols (%, ₹, &), brackets, dashes and quotes to words or pauses, and the danda to "." as
  Indic-TTS's own inference/src/utils/text.py does.

No logging here: the text is health information and is never logged.
"""

import re
import unicodedata

from .languages import SUPPORTED

MAX_CHUNK_CHARS = 220  # a longer "sentence" is split again at commas, then at spaces
SENTENCE_END = "।॥?!"

# Digits written in Devanagari or Bengali script -> ASCII, so one number parser handles all three languages.
_NATIVE_DIGITS = {ord(c): str(i) for i, c in enumerate("०१२३४५६७८९")}
_NATIVE_DIGITS.update({ord(c): str(i) for i, c in enumerate("০১২৩৪৫৬৭৮৯")})

# Letter names for spelling acronyms. English follows Indic-TTS's inference/src/utils/alphabet2phone.json.
LETTERS = {
    "hi": dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", [
        "ए", "बी", "सी", "डी", "ई", "एफ़", "जी", "एच", "आई", "जे", "के", "एल", "एम", "एन", "ओ", "पी", "क्यू", "आर",
        "एस", "टी", "यू", "वी", "डब्ल्यू", "एक्स", "वाई", "ज़ेड"])),
    "bn": dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", [
        "এ", "বি", "সি", "ডি", "ই", "এফ", "জি", "এইচ", "আই", "জে", "কে", "এল", "এম", "এন", "ও", "পি", "কিউ", "আর",
        "এস", "টি", "ইউ", "ভি", "ডাবলিউ", "এক্স", "ওয়াই", "জেড"])),
    "en": dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", [
        "aey", "bee", "see", "dee", "eee", "eff", "jee", "ech", "aai", "jay", "kay", "ell", "em", "en", "oh", "pee",
        "kyuu", "aar", "es", "tea", "you", "vee", "doubleu", "ex", "why", "zedd"])),
}

# Capitalised words that are said as words, not spelled out.
WORDS = {
    "ASHA": {"hi": "आशा", "bn": "আশা", "en": "asha"},
    "OK": {"hi": "ओके", "bn": "ওকে", "en": "okay"},
}

SYMBOLS = {
    "%": {"hi": "प्रतिशत", "bn": "শতাংশ", "en": "percent"},
    "&": {"hi": "और", "bn": "ও", "en": "and"},
    "+": {"hi": "प्लस", "bn": "প্লাস", "en": "plus"},
}
RUPEES = {"hi": "रुपये", "bn": "টাকা", "en": "rupees"}
DECIMAL_POINT = {"hi": "दशमलव", "bn": "দশমিক", "en": "point"}
_EN_ABBREVIATIONS = {"mr", "mrs", "ms", "dr", "st", "smt", "shri", "no", "vs"}
_EN_TITLES = {"Dr.": "Doctor", "Mr.": "Mister", "Mrs.": "Missus", "Smt.": "Shrimati"}


class NothingToSpeak(ValueError):
    """The text has nothing speakable in it (only punctuation, emoji, ...)."""


# --- sentence splitting -------------------------------------------------------------------------------------

def split_sentences(text: str, lang: str = "hi") -> list[str]:
    """Split on । ॥ ? ! and "." (not a decimal point, not an English title such as "Dr."), and on newlines.

    The terminator stays with its sentence. Sentences longer than MAX_CHUNK_CHARS are split again at commas
    (then spaces) so each synthesis call gets a sentence-sized input.
    """
    sentences, start, i, n = [], 0, 0, len(text)
    while i < n:
        ch = text[i]
        end = False
        if ch == "\n":
            end = True
        elif ch in SENTENCE_END:
            end = True
        elif ch == ".":
            prev, nxt = text[i - 1] if i else "", text[i + 1] if i + 1 < n else ""
            word = re.search(r"([A-Za-z]+)$", text[start:i])
            if prev.isdigit() and nxt.isdigit():
                end = False
            elif lang == "en" and word and word.group(1).lower() in _EN_ABBREVIATIONS:
                end = False
            else:
                end = True
        if end:
            while i + 1 < n and (text[i + 1] in SENTENCE_END or text[i + 1] in ".\"'”’)"):
                i += 1
            sentences.append(text[start:i + 1])
            start = i + 1
        i += 1
    sentences.append(text[start:])
    out = []
    for s in sentences:
        s = " ".join(s.split())
        if s:
            out.extend(_split_long(s))
    return out


def _split_long(sentence: str, limit: int = MAX_CHUNK_CHARS) -> list[str]:
    if len(sentence) <= limit:
        return [sentence]
    parts, current = [], ""
    for piece in re.split(r"(?<=[,;:—–])\s+", sentence):
        if current and len(current) + 1 + len(piece) > limit:
            parts.append(current)
            current = piece
        else:
            current = f"{current} {piece}".strip()
    parts.append(current)
    out = []
    for part in parts:  # still too long: cut at the last space before the limit
        while len(part) > limit:
            cut = part.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            out.append(part[:cut].strip())
            part = part[cut:].strip()
        if part:
            out.append(part)
    return out


# --- numbers --------------------------------------------------------------------------------------------------

def number_to_words(value: int, lang: str) -> str:
    if lang == "en":
        from num2words import num2words

        return num2words(value, lang="en_IN")
    from indic_numtowords import num2words

    return num2words(value, lang=lang)


def _digits_one_by_one(digits: str, lang: str) -> str:
    return " ".join(number_to_words(int(d), lang) for d in digits)


_NUMBER = re.compile(r"\d{1,3}(?:,\d{2,3})+(?![\d,])|\d+(?:\.\d+)?")
_EN_ORDINAL = re.compile(r"\b(\d+)(st|nd|rd|th)\b", re.IGNORECASE)
_RUPEE = re.compile(r"(?:₹|\bRs\.?)\s*(\d[\d,]*(?:\.\d+)?)")


def _number_words(match: re.Match, lang: str) -> str:
    raw = match.group(0)
    if "," in raw:
        raw = raw.replace(",", "")
    whole, _, fraction = raw.partition(".")
    if len(whole) > 9 or (len(whole) > 1 and whole.startswith("0")):  # phone numbers, IDs: digit by digit
        words = _digits_one_by_one(whole, lang)
    else:
        words = number_to_words(int(whole), lang)
    if fraction:
        words += f" {DECIMAL_POINT[lang]} {_digits_one_by_one(fraction, lang)}"
    # Keep native suffixes attached (১২টি -> বারোটি, 12वीं -> बारहवीं); separate from Latin letters and digits.
    before = match.string[match.start() - 1] if match.start() else " "
    after = match.string[match.end()] if match.end() < len(match.string) else " "
    lead = " " if before.isascii() and before.isalnum() else ""
    tail = " " if after.isascii() and after.isalnum() else ""
    return f"{lead}{words}{tail}"


def spell_numbers(text: str, lang: str) -> str:
    text = text.translate(_NATIVE_DIGITS)
    text = _RUPEE.sub(lambda m: f"{m.group(1)} {RUPEES[lang]}", text)
    if lang == "en":
        from num2words import num2words

        text = _EN_ORDINAL.sub(lambda m: f" {num2words(int(m.group(1)), lang='en', to='ordinal')} ", text)
    return _NUMBER.sub(lambda m: _number_words(m, lang), text)


# --- Latin script inside Hindi / Bengali ------------------------------------------------------------------------

# (roman, Devanagari, Bengali) consonants, longest first.
_CONSONANTS = [
    ("chh", "छ", "ছ"), ("ksh", "क्ष", "ক্ষ"),
    ("kh", "ख", "খ"), ("gh", "घ", "ঘ"), ("ch", "च", "চ"), ("jh", "झ", "ঝ"), ("th", "थ", "থ"), ("dh", "ध", "ধ"),
    ("ph", "फ", "ফ"), ("bh", "भ", "ভ"), ("sh", "श", "শ"), ("ck", "क", "ক"),
    ("b", "ब", "ব"), ("c", "क", "ক"), ("d", "ड", "ড"), ("f", "फ़", "ফ"), ("g", "ग", "গ"), ("h", "ह", "হ"),
    ("j", "ज", "জ"), ("k", "क", "ক"), ("l", "ल", "ল"), ("m", "म", "ম"), ("n", "न", "ন"), ("p", "प", "প"),
    ("q", "क", "ক"), ("r", "र", "র"), ("s", "स", "স"), ("t", "ट", "ট"), ("v", "व", "ভ"), ("w", "व", "ব"),
    ("x", "क्स", "ক্স"), ("y", "य", "য়"), ("z", "ज़", "জ"),
]
# (roman, Devanagari independent, Devanagari sign, Bengali independent, Bengali sign), longest first.
_VOWELS = [
    ("aa", "आ", "ा", "আ", "া"), ("ai", "ऐ", "ै", "ঐ", "ৈ"), ("au", "औ", "ौ", "ঔ", "ৌ"), ("ee", "ई", "ी", "ঈ", "ী"),
    ("ay", "ए", "े", "এ", "ে"), ("ey", "ए", "े", "এ", "ে"),
    ("ii", "ई", "ी", "ঈ", "ী"), ("oo", "ऊ", "ू", "ঊ", "ূ"), ("uu", "ऊ", "ू", "ঊ", "ূ"), ("ou", "औ", "ौ", "ঔ", "ৌ"),
    ("a", "अ", "", "আ", "া"), ("e", "ए", "े", "এ", "ে"), ("i", "इ", "ि", "ই", "ি"), ("o", "ओ", "ो", "ও", "ো"),
    ("u", "उ", "ु", "উ", "ু"),
]
_VIRAMA = {"hi": "्", "bn": "্"}
_LONG_A = {"hi": "ा", "bn": "া"}
_LONG_I = {"hi": "ी", "bn": "ী"}


def transliterate_word(word: str, lang: str) -> str:
    """Rough phonetic Roman -> Devanagari/Bengali, for Latin words inside a Hindi or Bengali sentence.

    Indic-TTS's own pipeline uses the IndicXlit neural transliterator here; it needs fairseq, which does not
    install on Python 3.12, so this is a small rule-based stand-in. It aims at something sayable, not at the
    correct native spelling (Lakshmipur -> लक्श्मिपुर rather than लक्ष्मीपुर).
    """
    script = 1 if lang == "hi" else 2
    w, out, i, after_consonant = word.lower(), [], 0, False
    while i < len(w):
        for roman, *forms in _VOWELS:
            if roman in ("ay", "ey") and w[i + 2:i + 3] in tuple("aeiou"):
                continue  # Mayank: a + y-consonant, not the "ay" of Today
            if w.startswith(roman, i):
                independent, sign = (forms[0], forms[1]) if lang == "hi" else (forms[2], forms[3])
                at_end = i + len(roman) == len(w)
                if after_consonant:
                    out.append(_LONG_A[lang] if roman == "a" and at_end else sign)
                else:
                    out.append(independent)
                i += len(roman)
                after_consonant = False
                break
        else:
            for roman, *forms in _CONSONANTS:
                if w.startswith(roman, i):
                    if roman == "y" and after_consonant and (i + 1 == len(w) or w[i + 1] not in "aeiou"):
                        out.append(_LONG_I[lang])  # "y" as a vowel: Bobby, Mithy
                        after_consonant = False
                    else:
                        if after_consonant:
                            out.append(_VIRAMA[lang])
                        out.append(forms[script - 1])
                        after_consonant = True
                    i += len(roman)
                    break
            else:
                i += 1  # not a letter we map (apostrophe etc.)
    return "".join(out)


_LATIN_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")


def _latin_word(match: re.Match, lang: str) -> str:
    word = match.group(0)
    bare = word.split("'")[0]
    if bare.upper() in WORDS:
        return WORDS[bare.upper()][lang]
    if lang == "en":
        if bare.isupper() and 2 <= len(bare) <= 5:
            return " ".join(LETTERS["en"][c] for c in bare)
        return word
    if bare.isupper() and len(bare) <= 6:
        # Bengali: পিএইচসি, as news writes it. Hindi: पी एच सी, one letter name per word: written as one word
        # (एएनएम, ओआरएस) the Hindi voice ran the letters together and they were heard as "एनएम", "रएस" (29 Nov)
        return (" " if lang == "hi" else "").join(LETTERS[lang][c] for c in bare)
    if len(bare) == 1:
        return LETTERS[lang][bare.upper()]
    return transliterate_word(bare, lang)


# --- whole-sentence normalisation ---------------------------------------------------------------------------------

_QUOTES = dict.fromkeys(map(ord, "\"“”„«»‘’`"), " ")
_PAUSES = dict.fromkeys(map(ord, "()[]{}—–;:"), ",")


def normalize(sentence: str, lang: str) -> str:
    """One sentence -> text for the `lang` model. Returns "" if nothing in it can be spoken."""
    if lang not in SUPPORTED:
        raise ValueError(lang)
    text = unicodedata.normalize("NFKC", sentence) if lang == "en" else sentence
    text = text.replace("।", ".").replace("॥", ".").replace("|", ".")
    text = re.sub(r"\.{2,}", ".", text)
    if lang != "en":
        text = text.translate(_QUOTES)
    else:  # keep apostrophes inside words (Ramesh ji's)
        for title, word in _EN_TITLES.items():
            text = re.sub(rf"\b{re.escape(title)}", word, text)
        text = re.sub(r"(?<![A-Za-z])'|'(?![A-Za-z])", " ", text.translate(dict.fromkeys(map(ord, "\"“”„«»`"), " ")))
        text = text.replace("’", "'").replace("‘", " ")
    text = text.translate(_PAUSES)
    text = re.sub(r"(?<=\d)\s*-\s*(?=\d)", " - ", text)
    for symbol, words in SYMBOLS.items():
        text = text.replace(symbol, f" {words[lang]} ")
    text = text.replace("/", " ")
    text = spell_numbers(text, lang)
    text = _LATIN_WORD.sub(lambda m: _latin_word(m, lang), text)
    text = " ".join(text.split())
    text = re.sub(r"\s+([,.?!])", r"\1", text)
    text = re.sub(r"([,.?!])(?:[,.?!]+)", r"\1", text).strip(" ,")
    if not re.search(r"\w", text):
        return ""
    if text[-1] not in ".!?":
        text += " ."  # as Indic-TTS's normaliser does: the models were trained on punctuated sentences
    return text


def keep_vocabulary(text: str, vocabulary: set[str]) -> str:
    """Drop characters the model has no symbol for (the tokenizer would otherwise log the whole text)."""
    kept = "".join(ch if ch in vocabulary else " " for ch in text)
    return " ".join(kept.split())


def prepare(text: str, lang: str, vocabulary: set[str] | None = None) -> list[str]:
    """Whole request text -> normalised sentences ready for synthesis. Raises NothingToSpeak if none."""
    out = []
    for sentence in split_sentences(text, lang):
        normal = normalize(sentence, lang)
        if vocabulary is not None:
            normal = keep_vocabulary(normal, vocabulary)
        if normal and re.search(r"\w", normal):
            out.append(normal)
    if not out:
        raise NothingToSpeak("text has nothing to speak (only punctuation or symbols)")
    return out

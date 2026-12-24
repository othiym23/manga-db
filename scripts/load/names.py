"""Creator names in NDL authority form: reading normalization and comma form.

Pure rules, no I/O; people.py applies them to each 著者 record.

- Readings are NFKC-normalized, hiragana becomes katakana, and historical kana
  are written as pronounced (NDL 「読みの基準」 §7(1)-(3): ヰ→イ, ヱ→エ, ヲ→オ,
  ヂ→ジ, ヅ→ズ, ヷ→ヴァ, ヸ→ヴィ, ヹ→ヴェ, ヺ→ヴォ). The 名前 keeps its own
  characters.
- A person's name is written family name, 「, 」, given name (NDL 個人典拠
  §3-2-1/2; the reading follows it, 「読みの基準」 §4(6)). A pen name with no
  family/given split is one unit (個人典拠 §3-3-1).
- Where Airtable lacks the comma, it is derived from romaji written
  「SURNAME Givenname」 (design.md, "Loaders / people.py"): the ヨミ is split
  where its Hepburn romanization equals the surname (exactly, else with long
  vowels folded), and the 名前 where either half matches its half of the ヨミ.
  Only one consistent split is accepted.
- reading_problem mirrors the four CHECKs of domain name_reading
  (supabase/migrations/20261211000100_creator_names.sql), so a skip names its
  reason instead of failing the write.

pykakasi (kana readings and romanization of kanji) is created on first use, so
importing this module does no dictionary work.
"""

import re
import unicodedata
from dataclasses import dataclass

SEP = ", "
SEVERAL = re.compile("[/／]")
# The surname in capitals, macron and circumflex vowels included (ŌTSUKI).
ROMAJI = re.compile(r"^([A-ZĀĒĪŌŪÂÊÎÔÛ][A-ZĀĒĪŌŪÂÊÎÔÛ'\-]+) +(\S.*)$")


def _ranges(*pairs: tuple[int, int]) -> str:
    """A regex character class body for the code-point ranges given."""
    return "".join(f"{re.escape(chr(a))}-{re.escape(chr(b))}" for a, b in pairs)


# Ranges of domain name_reading (built with chr(), not \u escapes).
KATAKANA_LETTER = re.compile(f"[{_ranges((0x30A1, 0x30FA))}]")
FORBIDDEN = {
    "hiragana": re.compile(f"[{_ranges((0x3040, 0x309F))}]"),
    "kanji": re.compile(
        f"[{_ranges((0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF))}]"
    ),
    "full-width or half-width form": re.compile(
        f"[{_ranges((0xFF01, 0xFF5E), (0xFF61, 0xFF9F))}]"
    ),
}
BAD_COMMA = re.compile(",($| {2}|[^ ])")

HIRAGANA_TO_KATAKANA = {c: c + 0x60 for c in [*range(0x3041, 0x3097), 0x309D, 0x309E]}
# Spacing voiced/semi-voiced marks -> combining, so NFC composes ワ゛ into ヷ.
SPACING_MARKS = {0x309B: 0x3099, 0x309C: 0x309A}
HISTORICAL = [
    ("ヷ", "ヴァ"),
    ("ヸ", "ヴィ"),
    ("ヹ", "ヴェ"),
    ("ヺ", "ヴォ"),
    ("ヰ", "イ"),
    ("ヱ", "エ"),
    ("ヲ", "オ"),
    ("ヂ", "ジ"),
    ("ヅ", "ズ"),
]
# A surname romaji matches a kana head when they agree after folding.
# Spelling habits fold on both sides (design.md: oh -> o, wi/we/wo -> i/e/o,
# m -> n before a labial). Long vowels fold only on the kana side, because the
# romaji may write one short (SATO for サトウ) but a long vowel it writes
# (SATOU) is not dropped. A separate ア or イ is not a long vowel (ヤザワ|アイ),
# so aa and ii fold only where ー wrote them (アヤーネロ ~ AYANERO): ー is
# removed before romanizing.
# du/di: ヅ and ヂ as some romanize them (IDUMIYA for イヅミヤ); the ヨミ is
# normalized to ズ and ジ, which Hepburn writes zu and ji.
SPELLING_FOLDS = [
    ("oh", "o"),
    ("wi", "i"),
    ("we", "e"),
    ("wo", "o"),
    ("du", "zu"),
    ("di", "ji"),
]
LONG_VOWEL_FOLDS = [("ou", "o"), ("oo", "o"), ("uu", "u"), ("ei", "e")]
NO_START = "ー・"  # never the first character after a split


@dataclass(frozen=True)
class Names:
    name: str
    reading: str
    romaji: str


@dataclass(frozen=True)
class Outcome:
    names: Names | None
    derived: bool
    skip: str | None
    notes: tuple[str, ...]


def normalize_reading(text: str) -> tuple[str, list[str]]:
    """NFKC, hiragana -> katakana, historical kana as pronounced; one note per
    kind of historical kana converted, as 「ヰ→イ」."""
    text = unicodedata.normalize("NFKC", text.translate(SPACING_MARKS))
    text = unicodedata.normalize("NFC", text.translate(HIRAGANA_TO_KATAKANA))
    notes = []
    for old, new in HISTORICAL:
        if old in text:
            notes.append(f"{old}→{new}")
            text = text.replace(old, new)
    return text, notes


def reading_problem(text: str) -> str | None:
    """Why domain name_reading would reject text, or None."""
    if not KATAKANA_LETTER.search(text):
        return "reading has no katakana letter"
    found = [
        f"{label} {''.join(sorted(set(pattern.findall(text))))}"
        for label, pattern in FORBIDDEN.items()
        if pattern.search(text)
    ]
    if found:
        return "reading has " + "; ".join(found)
    if BAD_COMMA.search(text):
        return "reading has a comma not followed by exactly one space"
    if text.count(SEP) > 1:
        return "reading has more than one comma"
    if re.search(r"^\s|\s$", text):
        return "reading has leading or trailing space"
    if any(unicodedata.category(c) == "Cc" for c in text):
        return "reading has a control character"
    return None


_kakasi = None


def _convert(text: str) -> list[dict[str, str]]:
    global _kakasi
    if _kakasi is None:
        import pykakasi

        _kakasi = pykakasi.kakasi()
    return _kakasi.convert(text)


def _hepburn(text: str) -> str:
    return "".join(part["hepburn"] for part in _convert(text))


def _kana(text: str) -> str:
    """Katakana reading, normalized like a ヨミ."""
    return normalize_reading("".join(part["kana"] for part in _convert(text)))[0]


def _spelling_fold(romaji: str) -> str:
    text = unicodedata.normalize("NFKD", romaji.lower())
    text = "".join(c for c in text if c.isalpha())
    for old, new in SPELLING_FOLDS:
        text = text.replace(old, new)
    return re.sub("m(?=[bmp])", "n", text)


def _romanizes_to(text: str, surname: str) -> bool:
    """text (kana or kanji) romanizes to surname, exactly or folded."""
    if _hepburn(text) == surname.lower():
        return True
    roman = _hepburn(text.replace("ー", "")).lower()
    for old, new in LONG_VOWEL_FOLDS:
        roman = roman.replace(old, new)
    return _spelling_fold(roman) == _spelling_fold(surname)


def _left(text: str, i: int) -> str:
    """The part before split point i, with a ・ at the comma dropped."""
    return text[:i].removesuffix("・")


def _points(text: str) -> list[int]:
    return [i for i in range(1, len(text)) if text[i] not in NO_START]


def _reading_splits(reading: str, surname: str) -> list[int]:
    """Split points of reading whose head romanizes to surname, exactly or
    folded. Both kinds count: SATO matches サト exactly but means サトウ."""
    return [j for j in _points(reading) if _romanizes_to(_left(reading, j), surname)]


def _kana_backed(name: str, i: int, left: str, right: str) -> bool:
    """A half of name split at i reads as its half of the reading: by its
    dictionary reading, or literally (kana names)."""
    head, tail = _left(name, i), name[i:]
    return (
        _kana(head) == left
        or _kana(tail) == right
        or normalize_reading(head)[0] == left
        or normalize_reading(tail)[0] == right
    )


def _pairs(name: str, reading: str, surname: str) -> list[tuple[int, int]]:
    """(reading split, name split) pairs: those backed by kana, else those
    whose name head romanizes to the surname."""
    splits = _reading_splits(reading, surname)
    backed = [
        (j, i)
        for j in splits
        for i in _points(name)
        if _kana_backed(name, i, _left(reading, j), reading[j:])
    ]
    if backed:
        return backed
    romanized = [i for i in _points(name) if _romanizes_to(_left(name, i), surname)]
    return [(j, i) for j in splits for i in romanized]


def _derive(name: str, reading: str, surname: str, given: str) -> Names | str:
    """The comma form of name and reading split at surname, or why not."""
    reading = reading.replace(" ", "")
    name = name.replace(" ", "").replace("　", "")
    if not _reading_splits(reading, surname):
        return "no single split in ヨミ: none matches the surname"
    pairs = _pairs(name, reading, surname)
    if len(pairs) != 1:
        return f"no single split: {len(pairs)} ヨミ/名前 pairs fit"
    j, i = pairs[0]
    return Names(
        f"{_left(name, i)}{SEP}{name[i:]}",
        f"{_left(reading, j)}{SEP}{reading[j:]}",
        f"{surname.title()}{SEP}{given}",
    )


def settle(name: str, reading: str, romaji: str) -> Outcome:
    """The NDL form of one 著者's names, or the reason to skip the record."""
    if any(SEVERAL.search(v) for v in (name, reading, romaji)):
        return Outcome(None, False, "several names (／ or /)", ())
    normalized, notes = normalize_reading(reading)

    def skip(reason: str) -> Outcome:
        return Outcome(None, False, reason, tuple(notes))

    derived = False
    match = ROMAJI.match(romaji)
    if any(SEP in v for v in (name, normalized, romaji)):
        names = Names(name, normalized, romaji)
    elif match and not match.group(2).isupper():
        result = _derive(name, normalized, match.group(1), match.group(2))
        if isinstance(result, str):
            return skip(result)
        names, derived = result, True
    else:
        names = Names(name, normalized, romaji)
    if problem := reading_problem(names.reading):
        return skip(problem)
    if len({v.count(SEP) for v in (names.name, names.reading, names.romaji)}) > 1:
        return skip("comma form differs between 名前, ヨミ and romaji")
    return Outcome(names, derived, None, tuple(notes))

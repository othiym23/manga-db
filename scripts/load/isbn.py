"""Pure ISBN helpers: normalization and recovery from Amazon and publisher URLs.

``normalize`` mirrors the database's ``isbn_normalize`` (NFKC, upper case,
hyphens and white space removed, ISBN-10 converted to ISBN-13) and also accepts
an ``ISBN`` prefix (the database does not; issue #22).
"""

import re
import unicodedata

# Hyphen-like characters the database strips: U+2010..U+2015, U+2212, U+30FC.
_DASHES = "-" + "".join(map(chr, [*range(0x2010, 0x2016), 0x2212, 0x30FC]))
_STRIP = re.compile(f"[{re.escape(_DASHES)}\\s]")
_AMAZON = re.compile(r"/(?:dp|gp/product)/([0-9A-Za-z]{10})(?=[/?#]|$)")
_ISBN13_IN_URL = re.compile(r"(?<!\d)(?=(97[89]\d{10})(?!\d))")


def _check13(first12: str) -> str:
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(first12))
    return str((10 - total % 10) % 10)


def _valid10(s: str) -> bool:
    if not re.fullmatch(r"[0-9]{9}[0-9X]", s):
        return False
    total = sum((10 if c == "X" else int(c)) * (10 - i) for i, c in enumerate(s))
    return total % 11 == 0


def isbn10_to_13(s: str) -> str:
    """Convert a valid ISBN-10 to its ISBN-13; ValueError if invalid."""
    s = s.upper()
    if not _valid10(s):
        raise ValueError(f"not a valid ISBN-10: {s!r}")
    body = "978" + s[:9]
    return body + _check13(body)


def is_valid13(s: str) -> bool:
    """True for 13 digits with a correct check digit."""
    return bool(re.fullmatch(r"[0-9]{13}", s)) and _check13(s[:12]) == s[12]


def normalize(s: str) -> str | None:
    """Return the 13-digit ISBN for a typed or scanned value, or None."""
    t = _STRIP.sub("", unicodedata.normalize("NFKC", s).upper())
    t = t.removeprefix("ISBN").removeprefix(":")
    if is_valid13(t):
        return t
    if _valid10(t):
        return isbn10_to_13(t)
    return None


def _from_amazon(url: str | None) -> str | None:
    if not url:
        return None
    m = _AMAZON.search(url)
    if not m:
        return None
    asin = m.group(1).upper()
    return isbn10_to_13(asin) if _valid10(asin) else None


def _from_publisher(url: str | None) -> str | None:
    if not url:
        return None
    for m in _ISBN13_IN_URL.finditer(url.replace("-", "")):
        if is_valid13(m.group(1)):
            return m.group(1)
    return None


def from_urls(amazon: str | None, publisher: str | None) -> tuple[str | None, bool]:
    """Return (isbn, conflict) from a record's Amazon and publisher URLs.

    Two different ISBNs give (None, True): store neither and list for review.
    """
    a, p = _from_amazon(amazon), _from_publisher(publisher)
    if a and p and a != p:
        return None, True
    return a or p, False

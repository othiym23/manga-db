"""Reading and composing a magazine issue's 491 code (定期刊行物JANコード).

The layout is the 雑誌コード 手引き 2025's (pp. 1, 2, 4–5, 10):
``491 Y1 Z1–Z5 V1V2 Y2 C``. The same rule as the SQL function
``read_magazine_code`` and ``app/shop/isbn.js``'s ``readMagazineCode``, all
three run over ``tests/magazine_code_cases.json`` (shop-magazines design D4).
The loader's plan is pure and tested without a database, so it reads codes
here rather than calling the SQL function.
"""

import datetime
from typing import NamedTuple

from isbn import is_valid13


class Reading(NamedTuple):
    """A 491 code's fields; the names are magazine_code_reading's."""

    雑誌コード: str
    増刊: bool
    月号: int | None
    year: int | None
    year_inferred: bool


def read(code: str | None, near: datetime.date | None = None) -> Reading | None:
    """The reading of a valid 491 code, or None.

    From 2026 the year is 20 and digits 4 and 12 (2026 or later, else no year
    and no 月号). Before 2026 (digit 4 is 0) only the ones digit is printed: the
    year is the one ending in it, no later than 2025, nearest ``near``'s year
    (ties: the later), or the latest such year with no ``near``. The 月号 is
    read only in the 月刊誌 range (雑誌コード starting 0 or 1) and 01–12.
    """
    if (
        code is None
        or len(code) != 13
        or not code.isascii()
        or not code.isdigit()
        or not code.startswith("491")
        or not is_valid13(code)
    ):
        return None
    y1, y2 = int(code[3]), int(code[11])
    year: int | None = None
    if y1 >= 2:
        year = 2000 + 10 * y1 + y2
        if year < 2026:
            year = None
    elif y1 == 0:
        latest = 2020 + y2 - (10 if y2 > 5 else 0)
        if near is None or near.year >= latest:
            year = latest
        else:
            below = near.year - (near.year - y2) % 10
            year = below if near.year - below < below + 10 - near.year else below + 10
    magazine = code[4:9]
    month = int(code[9:11])
    in_range = year is not None and magazine[0] in "01" and 1 <= month <= 12
    return Reading(
        雑誌コード=magazine,
        増刊=int(magazine[-1]) % 2 == 0,
        月号=month if in_range else None,
        year=year,
        year_inferred=y1 == 0,
    )


def _check_digit(first12: str) -> str:
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(first12))
    return str((10 - total % 10) % 10)


def compose(magazine: str, month: int, year: int) -> str:
    """The 491 code an issue of ``magazine`` dated ``year``年``month``月号 prints.

    Before 2026 the tens-digit place is 0, so issues ten years apart share it.
    """
    tens = (year // 10) % 10 if year >= 2026 else 0
    first12 = f"491{tens}{magazine}{month:02d}{year % 10}"
    return first12 + _check_digit(first12)


def designation(year: int, month: int) -> str:
    """The fixed 年月次 form of an issue's 巻次, unpadded: ``2027年1月号``."""
    return f"{year}年{month}月号"

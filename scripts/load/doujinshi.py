"""The 同人誌 step: Airtable 同人誌 -> 同人誌, its circle and event links, and one
owned copy (change doujinshi, design D11-D16; spec ingestion/airtable-loaders).
"""

import re
import unicodedata

import config


def parse_event(text: str | None) -> tuple[str, int] | None:
    """(即売会 優先名称, 回次) for an Airtable Event text, or None when it is empty.

    The text is NFKC-normalized and trimmed first, so Ｃ１０７ reads as C107.
    Raises ValueError for text no alias in config.EVENT_ALIASES reads, or a
    回次 outside 1-999 (design D12)."""
    normalized = unicodedata.normalize("NFKC", text or "").strip()
    if not normalized:
        return None
    for pattern, event in config.EVENT_ALIASES.items():
        match = re.fullmatch(pattern, normalized, re.IGNORECASE)
        if match and int(match.group(1)) >= 1:
            return event, int(match.group(1))
    raise ValueError(f"cannot read Event {text!r}")


def rating(value: str | None) -> tuple[str, bool]:
    """(成人指定, defaulted) for an Airtable Content rating (design D13).

    An empty rating gives config.DEFAULT_RATING with defaulted True. Raises
    ValueError for a value config.RATINGS doesn't map."""
    if not value:
        return config.DEFAULT_RATING, True
    try:
        return config.RATINGS[value], False
    except KeyError:
        raise ValueError(f"Content rating {value!r} has no 成人指定") from None

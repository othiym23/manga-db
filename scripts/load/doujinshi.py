"""The 同人誌 step: Airtable 同人誌 -> 同人誌, its circle and event links, and one
owned copy (change doujinshi, design D11-D16; spec ingestion/airtable-loaders).
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

import access_points
import config
from ledger import Desired
from report import Kind, Report

SOURCE = "同人誌"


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


@dataclass(frozen=True)
class Planned:
    """One 同人誌 record, as the step will load it."""

    record: str
    values: dict[str, Any]  # title, publication_date, purchase_url, notes
    rating: str  # 成人指定
    defaulted: bool  # the Content rating was empty
    event: tuple[str, int] | None  # (即売会 優先名称, 回次)
    circles: list[str]  # サークル record ids, in Airtable link order, no repeats


def plan(records: list[dict], report: Report) -> list[Planned]:
    """Each loadable record, in record-id order (design D11-D14).

    A blank 同人誌名 or an unknown Content rating is SKIPPED. An empty rating
    loads as config.DEFAULT_RATING (RATING_DEFAULTED, not failing). An Event
    the parser cannot read loads without an event (EVENT_UNPARSED, failing)."""
    planned = []
    for r in sorted(records, key=lambda r: r["id"]):
        f = r["fields"]
        title = (f.get("同人誌名") or "").strip()
        if not title:
            report.add(Kind.SKIPPED, SOURCE, r["id"], SOURCE, "no 同人誌名")
            continue
        try:
            value, defaulted = rating(f.get("Content rating"))
        except ValueError as err:
            report.add(Kind.SKIPPED, SOURCE, r["id"], SOURCE, str(err))
            continue
        if defaulted:
            report.add(
                Kind.RATING_DEFAULTED,
                SOURCE,
                r["id"],
                SOURCE,
                f"no Content rating: loaded as {value}, marked unchecked",
            )
        try:
            event = parse_event(f.get("Event"))
        except ValueError:
            report.add(
                Kind.EVENT_UNPARSED, SOURCE, r["id"], "同人誌_即売会_回次", f["Event"]
            )
            event = None
        planned.append(
            Planned(
                record=r["id"],
                values={
                    "title": title,
                    "publication_date": f.get("Publication date"),
                    "purchase_url": f.get("Purchase link"),
                    "notes": f.get("Notes"),
                },
                rating=value,
                defaulted=defaulted,
                event=event,
                circles=list(dict.fromkeys(f.get("サークル") or [])),
            )
        )
    return planned


def resolve_circles(
    p: Planned, circle_ids: dict[str, int], unknown_id: int, report: Report
) -> list[tuple[str, int]]:
    """(part, サークル_id) for each circle link, in order (design D14).

    part is the サークル record id, or "unknown" for the stand-in. A link to a
    circle that did not load is UNRESOLVED. No link at all gives the unknown
    stand-in (STAND_IN_CIRCLE); so do links none of which loaded."""
    if not p.circles:
        report.add(
            Kind.STAND_IN_CIRCLE,
            SOURCE,
            p.record,
            "同人誌_サークル",
            "no サークル link: linked to the unknown stand-in",
        )
        return [("unknown", unknown_id)]
    links = []
    for circle in p.circles:
        if circle in circle_ids:
            links.append((circle, circle_ids[circle]))
        else:
            report.add(
                Kind.UNRESOLVED,
                SOURCE,
                p.record,
                "同人誌_サークル",
                f"サークル link with {circle}: not loaded",
            )
    return links or [("unknown", unknown_id)]


def is_base_or_qualified(stored: str, base: str) -> bool:
    """Whether stored is base, or base plus a numeric qualifier " (n)".

    Compares strings: base is never read as a regex (it may hold "(", "[", ".")."""
    if stored == base:
        return True
    prefix = base + " ("
    rest = stored[len(prefix) :]
    return (
        stored.startswith(prefix)
        and rest.endswith(")")
        and rest[:-1].isascii()
        and rest[:-1].isdigit()
    )


def assign_access_points(
    bases: dict[str, str], existing: dict[str, str], taken: set[str]
) -> tuple[dict[str, str], set[str]]:
    """Record -> access point, and the records newly given a qualifier (D15).

    bases: record -> its base. existing: record -> the access point its 同人誌
    already has. taken: every access point in the database. A record keeps its
    stored value while that is its base or its base with a qualifier; the
    others get the base or the lowest free qualifier, in record-id order."""
    kept = {
        r: existing[r]
        for r in bases
        if r in existing and is_base_or_qualified(existing[r], bases[r])
    }
    fresh = {r: b for r, b in bases.items() if r not in kept}
    assigned = access_points.assign(fresh, taken | set(kept.values()))
    qualified = {r for r, ap in assigned.items() if ap != fresh[r]}
    return kept | assigned, qualified


def doujinshi_row(p: Planned, ap: str) -> Desired:
    """The 同人誌 row. 成人指定 is sticky: written once, then the owner's (D13)."""
    return Desired(
        source_table=SOURCE,
        source_record=p.record,
        target_table="同人誌",
        part="",
        natural={"典拠形アクセス・ポイント": ap},
        values=p.values | {"典拠形アクセス・ポイント": ap, "成人指定": p.rating},
        sticky=frozenset({"成人指定"}),
    )


def copy_row(record: str, doujinshi_id: int) -> Desired:
    """The one owned copy. Airtable has no status, so status and read_status
    are written once and then the owner's (design D11)."""
    natural = {"体現形_id": None, "同人誌_id": doujinshi_id, "copy_number": 1}
    return Desired(
        source_table=SOURCE,
        source_record=record,
        target_table="個別資料",
        part="",
        natural=natural,
        values=natural | {"status": "shelved", "read_status": "unread"},
        sticky=frozenset({"status", "read_status"}),
    )

"""The 同人誌 step: Airtable 同人誌 -> 同人誌, its circle and event links, its
作家 as credits, and one owned copy (change doujinshi, design D11-D16; change
doujinshi-loads, D4-D7; spec ingestion/airtable-loaders).
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg import sql

import access_points
import config
import ledger
import people
import storage
from ledger import Desired
from report import Kind, Report

SOURCE = "同人誌"
CIRCLE_SOURCE = "サークル"
COVER = "同人誌_書影"
AUTHOR_SOURCE = "著者"
WORK_SOURCE = "作品"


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
    authors: list[str]  # 作家 (著者) record ids, in Airtable link order, no repeats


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
                authors=list(dict.fromkeys(f.get("作家") or [])),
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


def resolve_credits(
    p: Planned, person_ids: dict[str, int], report: Report
) -> list[tuple[str, int]]:
    """(著者 record id, 個人_id) per 作家 link, in order (design D4).

    A 著者 record not in person_ids (not loaded as 個人) is UNRESOLVED and
    left out. When two records resolve to one 個人, the first keeps it."""
    credits: list[tuple[str, int]] = []
    for author in p.authors:
        if author not in person_ids:
            report.add(
                Kind.UNRESOLVED,
                SOURCE,
                p.record,
                "同人誌_関連",
                f"作家 link with {author}: not loaded as 個人",
            )
        elif person_ids[author] not in {i for _, i in credits}:
            credits.append((author, person_ids[author]))
    return credits


def guest_credits(
    credits: list[tuple[str, int]],
    circles: list[int],
    members: set[tuple[int, int]],
) -> list[tuple[str, int]]:
    """The credits whose 個人 is a member of none of circles (design D5).

    circles: the record's loaded circles, without the stand-in; with none,
    there is nothing to be a member of, so no credit is a guest.
    members: (個人_id, サークル_id) pairs."""
    if not circles:
        return []
    return [
        (author, person)
        for author, person in credits
        if not any((person, c) in members for c in circles)
    ]


def fanwork_links(
    planned: list[Planned],
    records: list[dict],
    doujinshi_ids: dict[str, int],
    work_ids: dict[str, int],
    report: Report,
) -> list[Desired]:
    """One 同人誌_著作 link per Series link (cut line A2, design D19).

    part is the 作品 record id; work_ids maps it to its main 著作. A link to a
    作品 that did not load is UNRESOLVED."""
    series = {r["id"]: r["fields"].get("Series") or [] for r in records}
    desired = []
    for p in planned:
        if p.record not in doujinshi_ids:
            continue
        for work in dict.fromkeys(series.get(p.record, [])):
            if work not in work_ids:
                report.add(
                    Kind.UNRESOLVED,
                    SOURCE,
                    p.record,
                    "同人誌_著作",
                    f"Series link with {work}: not loaded",
                )
                continue
            key = {"同人誌_id": doujinshi_ids[p.record], "著作_id": work_ids[work]}
            desired.append(
                Desired(SOURCE, p.record, "同人誌_著作", work, key, dict(key))
            )
    return desired


def place(wanted: list[int], fixed: dict[int, int]) -> dict[int, int]:
    """Position per wanted id (サークル_id or 個人_id), in Airtable order.

    A wanted id that is fixed keeps its position. Any other takes its rank
    (1-based, in wanted order) when no fixed link and no earlier wanted link
    has it, else the last position in use + 1 (design D7, the #223 fix)."""
    placed: dict[int, int] = {}
    for rank, other in enumerate(wanted, start=1):
        in_use = set(fixed.values()) | set(placed.values())
        if other in fixed:
            placed[other] = fixed[other]
        elif rank not in in_use:
            placed[other] = rank
        else:
            placed[other] = max(in_use) + 1
    return placed


def _links_now(
    conn: psycopg.Connection,
    table: str,
    column: str,
    doujinshi_ids: set[int],
    movable: set[tuple[int, int]],
) -> dict[int, tuple[dict[int, int], dict[int, int]]]:
    """同人誌_id -> (current, fixed), each {other id: display_order}.

    current is every link the 同人誌 has; fixed leaves out the
    (同人誌_id, other id) pairs in movable, the links ledger.apply may move
    (design D7)."""
    now: dict[int, tuple[dict[int, int], dict[int, int]]] = {
        i: ({}, {}) for i in doujinshi_ids
    }
    found = conn.execute(
        sql.SQL(
            'SELECT "同人誌_id", {}, display_order FROM {} WHERE "同人誌_id" = ANY(%s)'
        ).format(sql.Identifier(column), sql.Identifier(table)),
        (sorted(doujinshi_ids),),
    ).fetchall()
    for doujinshi_id, other, n in found:
        current, fixed = now[doujinshi_id]
        current[other] = n
        if (doujinshi_id, other) not in movable:
            fixed[other] = n
    return now


def cover_rows(
    conn: psycopg.Connection,
    images: storage.Images,
    ids: dict[str, int],
    attachments: dict[str, list[dict]],
    report: Report,
) -> list[Desired]:
    """同人誌_書影 rows: each record's Cover attachments, uploaded as they are
    read (Airtable's URLs expire), in record-id order (design D6).

    The first stored attachment is the main cover when the 同人誌 has no
    other main; is_main is written at insert only, so the owner picks the
    main cover afterwards. A cover of another type, or one that cannot be
    fetched or uploaded, is SKIPPED by images.store."""
    rows: list[Desired] = []
    for record, doujinshi_id in sorted(ids.items()):
        if not attachments.get(record):
            continue
        stored = images.store(
            COVER, doujinshi_id, attachments[record], report, SOURCE, record
        )
        candidate = stored[0].path if stored else None
        (other_main,) = conn.execute(
            'SELECT EXISTS (SELECT 1 FROM "同人誌_書影" WHERE "同人誌_id" = %s '
            "AND is_main AND image_path IS DISTINCT FROM %s)",
            (doujinshi_id, candidate),
        ).fetchone()
        main = storage.main_cover(candidate, other_main)
        for s in stored:
            natural = {"image_path": s.path}
            rows.append(
                Desired(
                    SOURCE,
                    record,
                    COVER,
                    storage.sha(s.path),
                    natural,
                    natural
                    | {
                        "同人誌_id": doujinshi_id,
                        "image_mime": s.mime,
                        "is_main": s.path == main,
                    },
                    # Never demoted or promoted: a second main would break
                    # 同人誌_書影_one_main_idx.
                    frozenset({"is_main"}),
                )
            )
    return rows


def _report_dropped_covers(
    conn: psycopg.Connection,
    seen: set[str],
    wanted: set[tuple[str, str]],
    skipped: set[str],
    report: Report,
) -> None:
    """GONE for each loaded cover of a record in seen that this run no longer
    gives: (record, part) not in wanted. The row and its object stay (D6). A
    record in skipped had a cover fail this run, so what it gives is not
    known: none of its covers is reported. Call only with images on."""
    found = conn.execute(
        "SELECT source_record, part, target_key FROM ingest.load_source "
        "WHERE source_table = %s AND target_table = %s "
        "ORDER BY source_record, part",
        (SOURCE, COVER),
    ).fetchall()
    for record, part, key in found:
        if record in seen and record not in skipped and (record, part) not in wanted:
            report.add(
                Kind.GONE,
                SOURCE,
                record,
                target=f"{COVER} {json.dumps(key, ensure_ascii=False, sort_keys=True)}",
                detail=f"no longer produced: {COVER} part {part}; kept in Postgres",
            )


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
        # Derived from the first circle: an owner's edit that the step now
        # derives too is taken as loaded (D7 amendment).
        adoptable=frozenset({"典拠形アクセス・ポイント"}),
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


def _iterations(
    conn: psycopg.Connection, events: set[tuple[str, int]]
) -> dict[tuple[str, int], int]:
    """(即売会 優先名称, 回次) -> 即売会_回次 id, creating missing iterations.

    Iterations belong to no single record, so they stay outside the ledger: the
    loader never updates or deletes one (design D11)."""
    ids = {}
    for name, number in sorted(events):
        found = conn.execute(
            'SELECT id FROM "即売会" WHERE "優先名称" = %s', (name,)
        ).fetchone()
        if found is None:
            raise RuntimeError(
                f"即売会 {name} is not in the database: add it or fix "
                "config.EVENT_ALIASES"
            )
        conn.execute(
            'INSERT INTO "即売会_回次" ("即売会_id", "回次") VALUES (%s, %s) '
            'ON CONFLICT ("即売会_id", "回次") DO NOTHING',
            (found[0], number),
        )
        (ids[(name, number)],) = conn.execute(
            'SELECT id FROM "即売会_回次" WHERE "即売会_id" = %s AND "回次" = %s',
            (found[0], number),
        ).fetchone()
    return ids


def step(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: Report,
    images: storage.Images | None = None,
) -> None:
    """Load every 同人誌 record (design D11; doujinshi-loads D7). Never commits."""
    records = all_records[SOURCE]
    # Airtable may reorder a record's circles: positions are rewritten row by
    # row, so the order key is checked at commit.
    conn.execute(
        'SET CONSTRAINTS "同人誌_サークル_同人誌_id_display_order_key", '
        '"同人誌_関連_同人誌_id_display_order_key" DEFERRED'
    )

    # 1. Circle ids (rows that still exist), the unknown stand-in, and every
    # stand-in.
    existing_circles = {
        i for (i,) in conn.execute('SELECT id FROM "サークル"').fetchall()
    }
    circle_ids = {
        r: k["id"]
        for r, k in ledger.target_keys(conn, CIRCLE_SOURCE, "サークル").items()
        if k["id"] in existing_circles
    }
    (unknown_id,) = conn.execute(
        "SELECT \"サークル_id\" FROM stand_in_circle WHERE kind = 'unknown'"
    ).fetchone()
    stand_ins = {
        i for (i,) in conn.execute('SELECT "サークル_id" FROM stand_in_circle')
    }

    # 2. Plan, circles, credits and iterations.
    planned = plan(records, report)
    seen = {p.record for p in planned}
    links = {
        p.record: resolve_circles(p, circle_ids, unknown_id, report) for p in planned
    }
    person_ids = people.person_ids(conn, all_records[AUTHOR_SOURCE])
    credits = {p.record: resolve_credits(p, person_ids, report) for p in planned}
    iterations = _iterations(conn, {p.event for p in planned if p.event})

    # 3. The 同人誌 this step loaded before, whose rows still exist.
    stored = dict(
        conn.execute('SELECT id, "典拠形アクセス・ポイント" FROM "同人誌"').fetchall()
    )
    loaded = {
        r: k["id"]
        for r, k in ledger.target_keys(conn, SOURCE, "同人誌").items()
        if k["id"] in stored
    }

    # 4. Withdraw the circle links and credits no record gives any more, so
    # that what is read next is what stays (design D7).
    # A record with an UNRESOLVED link on the table keeps its links: the
    # other end did not load, so the link was not removed (D8).
    for target, wanted in (("同人誌_サークル", links), ("同人誌_関連", credits)):
        flagged = report.flagged(SOURCE, target)
        ledger.withdraw(
            conn,
            SOURCE,
            target,
            lambda record, part, flagged=flagged: (
                record in seen and record not in flagged
            ),
            {(r, part) for r, pairs in wanted.items() for part, _ in pairs},
            report,
            # The stand-in circle's link is the loader's own fallback, not an
            # Airtable link: deleted without a LINK_REMOVED item (D8).
            silent=(lambda record, part: part == "unknown")
            if target == "同人誌_サークル"
            else None,
        )

    # 5. The links each loaded 同人誌 has now, and which the step will not move.
    # A loaded link this run does not want, which withdraw kept because its
    # other end did not load (UNRESOLVED), holds its position (final review I2).
    links_now = {
        target: _links_now(
            conn,
            target,
            column,
            set(loaded.values()),
            {(k["同人誌_id"], k[column]) for k in ledger.unedited(conn, SOURCE, target)}
            & {
                (loaded[r], other)
                for r, pairs in wanted.items()
                if r in loaded
                for _, other in pairs
            },
        )
        for target, column, wanted in (
            ("同人誌_サークル", "サークル_id", links),
            ("同人誌_関連", "個人_id", credits),
        )
    }

    def now(
        record: str, target: str = "同人誌_サークル"
    ) -> tuple[dict[int, int], dict[int, int]]:
        if record not in loaded:
            return {}, {}
        return links_now[target][loaded[record]]

    # 6. A stand-in only alone: a record that gives no circle wants none when
    # the owner's circle stands and the stand-in was never loaded for it. One
    # that was loaded stays wanted, so apply reports it kept-deleted.
    loaded_unknown = ledger.target_keys(conn, SOURCE, "同人誌_サークル", "unknown")
    for p in planned:
        if (
            [part for part, _ in links[p.record]] == ["unknown"]
            and any(c not in stand_ins for c in now(p.record)[1])
            and p.record not in loaded_unknown
        ):
            links[p.record] = []

    # 7. Place the wanted links around the fixed ones.
    placed = {
        p.record: place([c for _, c in links[p.record]], now(p.record)[1])
        for p in planned
    }
    placed_credits = {
        p.record: place(
            [i for _, i in credits[p.record]], now(p.record, "同人誌_関連")[1]
        )
        for p in planned
    }

    # A wanted link whose loaded row was deleted in Postgres is not recreated
    # (KEPT_DELETED), so it cannot be the first circle.
    linked_before = {
        (r, part)
        for (r, part) in conn.execute(
            "SELECT source_record, part FROM ingest.load_source "
            "WHERE source_table = %s AND target_table = '同人誌_サークル'",
            (SOURCE,),
        ).fetchall()
    }

    def first_circle(record: str) -> int:
        current = now(record)[0]
        alive = {
            circle: placed[record][circle]
            for part, circle in links[record]
            if (record, part) not in linked_before or circle in current
        }
        positions = now(record)[1] | (alive or placed[record])
        return min(positions, key=positions.__getitem__)

    # 8. Access points: the base from the database function, naming the circle
    # at the lowest position, then stable qualifiers (design D3, D15; D7).
    bases = {
        p.record: conn.execute(
            'SELECT "同人誌_典拠形アクセス・ポイント"(%s, %s, %s)',
            (
                p.values["title"],
                first_circle(p.record),
                iterations.get(p.event) if p.event else None,
            ),
        ).fetchone()[0]
        for p in planned
    }
    existing = {r: stored[i] for r, i in loaded.items()}
    assigned, qualified = assign_access_points(bases, existing, set(stored.values()))
    for p in planned:
        if p.record in qualified:
            stand_in = first_circle(p.record) in stand_ins
            report.add(
                Kind.ACCESS_POINT_QUALIFIED,
                SOURCE,
                p.record,
                SOURCE,
                f"same title, first circle and event as another 同人誌: "
                f"{assigned[p.record]}"
                + ("; circle is a stand-in" if stand_in else ""),
            )

    # The 同人誌 rows; a new one from an empty rating is marked unchecked,
    # and an existing one whose Airtable rating now differs is reported.
    keys = ledger.apply(
        conn, [doujinshi_row(p, assigned[p.record]) for p in planned], report
    )
    ids = {
        record: key["id"]
        for (_, record, target, _), key in keys.items()
        if target == "同人誌"
    }
    for p in planned:
        if p.record not in ids:
            continue  # deleted in Postgres (KEPT_DELETED)
        if ids[p.record] not in stored:
            if p.defaulted:
                conn.execute(
                    'INSERT INTO "同人誌_成人指定_未確認" ("同人誌_id") VALUES (%s)',
                    (ids[p.record],),
                )
            continue
        # An empty rating asserts nothing, so a designation set in the app is
        # not reported on every run.
        (current,) = conn.execute(
            'SELECT "成人指定" FROM "同人誌" WHERE id = %s', (ids[p.record],)
        ).fetchone()
        if not p.defaulted and p.rating != current:
            report.add(
                Kind.RATING_DIFFERS,
                SOURCE,
                p.record,
                SOURCE,
                f"Airtable gives {p.rating}; kept {current}",
            )

    # 9. Circle links at their placed positions; event and fanwork links are
    # withdrawn, then everything is applied (design D16).
    circle_links = [
        Desired(
            SOURCE,
            p.record,
            "同人誌_サークル",
            part,
            {"同人誌_id": ids[p.record], "サークル_id": circle},
            {
                "同人誌_id": ids[p.record],
                "サークル_id": circle,
                "display_order": placed[p.record][circle],
            },
        )
        for p in planned
        if p.record in ids
        for part, circle in links[p.record]
    ]
    credit_links = [
        Desired(
            SOURCE,
            p.record,
            "同人誌_関連",
            author,
            {"同人誌_id": ids[p.record], "個人_id": person},
            {
                "同人誌_id": ids[p.record],
                "個人_id": person,
                "display_order": placed_credits[p.record][person],
            },
        )
        for p in planned
        if p.record in ids
        for author, person in credits[p.record]
    ]
    event_links = [
        Desired(
            SOURCE,
            p.record,
            "同人誌_即売会_回次",
            "",
            {"同人誌_id": ids[p.record]},
            {"同人誌_id": ids[p.record], "即売会_回次_id": iterations[p.event]},
        )
        for p in planned
        if p.record in ids and p.event
    ]
    existing_works = {i for (i,) in conn.execute('SELECT id FROM "著作"').fetchall()}
    work_ids = {
        r: k["id"]
        for r, k in ledger.target_keys(conn, WORK_SOURCE, "著作").items()
        if k["id"] in existing_works
    }
    fanworks = fanwork_links(planned, records, ids, work_ids, report)
    for target, desired in (
        ("同人誌_即売会_回次", event_links),
        ("同人誌_著作", fanworks),
    ):
        still = {(d.source_record, d.part) for d in desired}
        flagged = report.flagged(SOURCE, target)
        ledger.withdraw(
            conn,
            SOURCE,
            target,
            lambda record, part, flagged=flagged: (
                record in seen and record not in flagged
            ),
            still,
            report,
        )
    applied = ledger.apply(
        conn, circle_links + credit_links + event_links + fanworks, report
    )

    # 10. A link placed off its rank, that was not there and was written now.
    for p in planned:
        if p.record not in ids:
            continue
        for target, field, wanted, positions in (
            ("同人誌_サークル", "サークル", links, placed),
            ("同人誌_関連", "作家", credits, placed_credits),
        ):
            current = now(p.record, target)[0]
            for rank, (part, other) in enumerate(wanted[p.record], start=1):
                n = positions[p.record][other]
                if (
                    n != rank
                    and other not in current
                    and (SOURCE, p.record, target, part) in applied
                ):
                    report.add(
                        Kind.POSITION_TAKEN,
                        SOURCE,
                        p.record,
                        target,
                        f"{field} link with {part} placed at {n}: "
                        f"position {rank} is held in Postgres",
                    )

    # 11. Credited 作家 who are members of none of the record's circles: a
    # finding about the data, reported on every run while it holds (D5).
    members = set(
        conn.execute('SELECT "個人_id", "サークル_id" FROM "個人_サークル"').fetchall()
    )
    person_aps = dict(
        conn.execute('SELECT id, "典拠形アクセス・ポイント" FROM "個人"').fetchall()
    )
    for p in planned:
        if p.record not in ids:
            continue
        circles_given = [c for _, c in links[p.record] if c not in stand_ins]
        for author, person in guest_credits(credits[p.record], circles_given, members):
            report.add(
                Kind.GUEST_CREDIT,
                SOURCE,
                p.record,
                "同人誌_関連",
                f"作家 {author} ({person_aps[person]}) is a member of none of "
                "the record's circles",
            )

    # Covers, with images on only (design D6).
    if images is not None:
        attachments = {r["id"]: r["fields"].get("Cover") or [] for r in records}
        start = len(report.items)
        covers = cover_rows(conn, images, ids, attachments, report)
        skipped = {
            i.source_record
            for i in report.items[start:]
            if i.kind is Kind.SKIPPED and i.target == COVER
        }
        ledger.apply(conn, covers, report)

    # One owned copy per record, then the records gone from Airtable, and,
    # with images, the covers a present record no longer gives.
    ledger.apply(conn, [copy_row(r, i) for r, i in sorted(ids.items())], report)
    ledger.report_gone(conn, SOURCE, {r["id"] for r in records}, report)
    if images is not None:
        _report_dropped_covers(
            conn, seen, {(d.source_record, d.part) for d in covers}, skipped, report
        )

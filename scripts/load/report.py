"""The review report: one row per item a loader wants the owner to look at."""

import csv
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

STAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"  # UTC, in the review file names
HEADER = [
    "kind",
    "source_table",
    "source_record",
    "target",
    "detail",
    "candidates",
    "title",  # the source record's Airtable primary field, when there is one
]


class Kind(StrEnum):
    SKIPPED = "skipped"
    MERGED = "merged"
    UNRESOLVED = "unresolved"
    KEPT_EDITED = "kept-edited"
    KEPT_DELETED = "kept-deleted"
    MOVED = "moved"
    GONE = "gone"
    UNKNOWN_CREDIT = "unknown-credit"
    COPY_PAIRING = "copy-pairing"
    SUPERSEDED = "superseded"
    EDITION_FROM_TITLE = "edition-from-title"
    ENGLISH_EDITION_UNKNOWN = "english-edition-unknown"
    ISBN_CONFLICT = "isbn-conflict"
    ISBN_REVIEW = "isbn-review"
    TWIN_DISAGREES = "twin-disagrees"
    NAME_DERIVED = "name-derived"
    KANA_CONVERTED = "kana-converted"
    AUTHORITY_REVIEW = "authority-review"
    DISCOVERED = "discovered"
    DISCOVERY_REVIEW = "discovery-review"
    KNOWN_AWAITING_ISBN = "known-awaiting-isbn"
    REQUEST_FAILED = "request-failed"
    HARVEST_WINDOW = "harvest-window"
    HARVEST_SKIPPED = "harvest-skipped"
    SUMMARY = "summary"
    ADOPTED_DISCOVERED = "adopted-discovered"
    SOURCE_CHECKED = "source-checked"  # a discovery search that returned a list
    ISBN_SET = "isbn-set"  # an ISBN written by the NDL lookup
    NDL_LOCK_HELD = "ndl-lock-held"  # a discovery run skipped: NDL lock held
    RELATION_KEPT = "relation-kept"  # a relation lost to another for one pair
    EVENT_UNPARSED = "event-unparsed"  # a 同人誌 Event the parser cannot read
    RATING_DEFAULTED = "rating-defaulted"  # empty Content rating, marked unchecked
    RATING_DIFFERS = "rating-differs"  # Airtable rating differs from the stored one
    STAND_IN_CIRCLE = "stand-in-circle"  # a 同人誌 with no サークル link
    ACCESS_POINT_QUALIFIED = "access-point-qualified"  # given (2), (3), ...
    ADD_ADDED = "add-added"  # a shop add that became a copy (#83)
    NAME_MISMATCH = "name-mismatch"  # a purchase's typed name vs its date and store
    ADD_KEPT = "add-kept"  # a shop add kept for the owner, with its reason
    ADD_WARNING = "add-warning"  # a shop add settled with a warning (#309, D17)
    RELEASE_CONFIRMED = (
        "release-confirmed"  # a 体現形 awaiting NDL confirmed by its record (#309, D6)
    )
    RELEASE_DIFFERS = (
        "release-differs"  # ... whose record reads another 巻次 or 出版社 (#309, D6)
    )
    RELEASE_FAILED = (
        "release-failed"  # confirm_release refused a record; looked up again in a week
    )
    PUBLISHER_VARIANT = (
        "publisher-variant"  # a printed 出版者 recorded as a variant (#309, D10)
    )
    PENDING_RELEASED = (
        "pending-released"  # a released discovered copy moved to want or queued (#282)
    )
    # The 雑誌 and 号 step (shop-magazines D12).
    AWAITING_DOUJINSHI = "awaiting-doujinshi"  # ガレット: moves to 同人誌 in #305
    DIGITAL_NOT_LOADED = "digital-not-loaded"  # a digital 号, or both's digital half
    JAN_NOT_STORED = "jan-not-stored"  # a 458 JAN or other code: not stored
    MAGAZINE_CODE_DISAGREES = "magazine-code-disagrees"  # no 雑誌コード recorded
    CODE_WITHHELD = "code-withheld"  # a 491 code that failed a check (fails the run)
    ISSUE_DATE_SUSPECT = "issue-date-suspect"  # a sale date far from its 月号
    ISSUE_NUMBER_AS_TYPED = (
        "issue-number-as-typed"  # a code-less 号's 巻次 kept as typed (D12)
    )
    # The 同人誌 step's credits and positions (doujinshi-loads D5, D7).
    GUEST_CREDIT = "guest-credit"  # a credited 作家 in none of the record's circles
    POSITION_TAKEN = "position-taken"  # a link placed after one held in Postgres
    # The coverage check (airtable-coverage-check D1).
    FOLDED = "folded"  # a twin folded into the row of its first twin (candidates)
    UNACCOUNTED = "unaccounted"  # fetched, but no step loaded or reported it
    UNKNOWN_FIELD = "unknown-field"  # a fetched field airtable_schema.json lacks
    LINK_REMOVED = "link-removed"  # a ledger link row removed in Airtable (#61)
    # A natural key that names several rows: the lowest primary key was adopted.
    AMBIGUOUS_KEY = "ambiguous-key"


# Kinds that make a run exit non-zero unless --allow-skips is given.
FAILING = {
    Kind.SKIPPED,
    Kind.MERGED,
    Kind.FOLDED,
    Kind.UNRESOLVED,
    Kind.EVENT_UNPARSED,
    Kind.CODE_WITHHELD,
}

# Kinds that name their source record as not loaded: the coverage check counts
# such a record as reported, not unaccounted (airtable-coverage-check D1).
NOT_LOADED = frozenset(
    {
        Kind.SKIPPED,
        Kind.MERGED,
        Kind.UNRESOLVED,
        Kind.KEPT_DELETED,
        Kind.AWAITING_DOUJINSHI,
        Kind.DIGITAL_NOT_LOADED,
    }
)


@dataclass(frozen=True)
class Item:
    kind: Kind
    source_table: str
    source_record: str
    target: str = ""
    detail: str = ""
    candidates: str = ""


class Report:
    def __init__(self) -> None:
        self.items: list[Item] = []
        # (source table, record id) of every record a step of this run created,
        # updated or confirmed a row from (D3); a row from an earlier run alone
        # does not count.
        self.loaded: set[tuple[str, str]] = set()

    def mark_loaded(self, source_table: str, source_record: str) -> None:
        self.loaded.add((source_table, source_record))

    def merge(self, other: "Report") -> None:
        """Take another report's items and loaded records (a committed step)."""
        self.items.extend(other.items)
        self.loaded |= other.loaded

    def add(
        self,
        kind: Kind,
        source_table: str,
        source_record: str,
        target: str = "",
        detail: str = "",
        candidates: str = "",
    ) -> None:
        self.items.append(
            Item(kind, source_table, source_record, target, detail, candidates)
        )

    def flagged(self, source_table: str, target_table: str) -> set[str]:
        """Records of source_table with a FAILING or RELATION_KEPT item on
        target_table (its target is the table, or starts with it and a space):
        withdraw leaves their links alone (airtable-coverage-check D8). An
        item marks only its own record: a row with several ledger sources
        (volumes' credits, reported once on the first) needs its caller to
        hold the other sources too (volumes._credit_rows, final review M1)."""
        return {
            item.source_record
            for item in self.items
            if item.source_table == source_table
            and (item.kind in FAILING or item.kind is Kind.RELATION_KEPT)
            and (
                item.target == target_table
                or item.target.startswith(target_table + " ")
            )
        }

    def counts(self) -> dict[Kind, int]:
        return dict(Counter(item.kind for item in self.items))

    def write_csv(
        self,
        directory: Path,
        titles: Mapping[tuple[str, str], str] | None = None,
        prefix: str = "load",
        stamp: str | None = None,
    ) -> Path:
        """Write every item to <directory>/<prefix>-<stamp>.csv.

        titles: (source table, record id) -> the record's title, so the owner
        can find it without looking the id up; empty for an item with no
        source record or one no longer in Airtable.
        stamp: the file's UTC timestamp (STAMP_FORMAT), now by default; the
        load passes its own so the coverage summary shares it."""
        titles = titles or {}
        directory.mkdir(parents=True, exist_ok=True)
        stamp = stamp or datetime.now(UTC).strftime(STAMP_FORMAT)
        path = directory / f"{prefix}-{stamp}.csv"
        with path.open("x", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(HEADER)
            for item in self.items:
                writer.writerow(
                    [
                        item.kind.value,
                        item.source_table,
                        item.source_record,
                        item.target,
                        item.detail,
                        item.candidates,
                        titles.get((item.source_table, item.source_record), ""),
                    ]
                )
        return path

    def exit_status(self, allow_skips: bool) -> int:
        if any(item.kind is Kind.UNACCOUNTED for item in self.items):
            return 1  # whatever allow_skips says
        failing = any(item.kind in FAILING for item in self.items)
        return 1 if failing and not allow_skips else 0

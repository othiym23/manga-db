"""The coverage check: every fetched Airtable record is loaded, reported or
excluded, and anything else fails the run (airtable-coverage-check D1, D5, D7).

Pure Python over the fetched records and the run's merged Report: it reads no
database. Table names are the --only names (`stores`, not 販売店); a table
nobody loads keeps its Airtable name.
"""

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import config
from report import NOT_LOADED, Kind, Report

UNACCOUNTED_DETAIL = "no step of this run loaded or reported this record"


class Category(StrEnum):
    LOADED = "loaded"
    REPORTED = "reported"
    EXCLUDED = "excluded"
    UNACCOUNTED = "unaccounted"


@dataclass
class TableCoverage:
    total: int
    counts: Counter[Category] = field(default_factory=Counter)
    discarded: int = 0
    not_run: int = 0
    reason: str | None = None


@dataclass(frozen=True)
class _Index:
    """What the report says, indexed once for the whole check."""

    loaded: frozenset[tuple[str, str]]
    folded: Mapping[tuple[str, str], frozenset[str]]  # record -> its twins
    reported: frozenset[tuple[str, str]]

    @classmethod
    def of(cls, report: Report) -> "_Index":
        folded: dict[tuple[str, str], set[str]] = {}
        reported: set[tuple[str, str]] = set()
        for item in report.items:
            key = (item.source_table, item.source_record)
            if item.kind is Kind.FOLDED:
                folded.setdefault(key, set()).add(item.candidates)
            elif item.kind in NOT_LOADED:
                reported.add(key)
        return cls(
            frozenset(report.loaded),
            {k: frozenset(v) for k, v in folded.items()},
            frozenset(reported),
        )

    def classify(self, table: str, record: str) -> Category:
        if table in config.EXCLUDED_TABLES:
            return Category.EXCLUDED
        key = (table, record)
        if key in self.loaded:
            return Category.LOADED
        # A folded twin writes nothing of its own: it is loaded when the twin
        # it folded into is (D1, rule 2; purchases' twins pass no Desired).
        if any((table, twin) in self.loaded for twin in self.folded.get(key, ())):
            return Category.LOADED
        if key in self.reported:
            return Category.REPORTED
        return Category.UNACCOUNTED


def classify(table: str, record: str, report: Report) -> Category:
    """One record's category: D1's four rules, first match wins."""
    return _Index.of(report).classify(table, record)


def check(
    records: Mapping[str, list[dict[str, Any]]],
    report: Report,
    checked: Sequence[str],
    discarded: Mapping[str, int] | None = None,
    not_run: Mapping[str, int] | None = None,
) -> dict[str, TableCoverage]:
    """Classify every record of each checked table, in `checked` order, and add
    one UNACCOUNTED item to `report` per unaccounted record. A table of a
    failed step (`discarded`) or never reached (`not_run`) only gets its count,
    and is not classified (D6)."""
    discarded = discarded or {}
    not_run = not_run or {}
    index = _Index.of(report)
    result: dict[str, TableCoverage] = {}
    for table in checked:
        rows = records.get(table, [])
        excluded = config.EXCLUDED_TABLES.get(table)
        cov = TableCoverage(len(rows), reason=excluded[1] if excluded else None)
        if table in discarded or table in not_run:
            cov.discarded = discarded.get(table, 0)
            cov.not_run = not_run.get(table, 0)
            result[table] = cov
            continue
        for r in rows:
            category = index.classify(table, r["id"])
            cov.counts[category] += 1
            if category is Category.UNACCOUNTED:
                report.add(Kind.UNACCOUNTED, table, r["id"], detail=UNACCOUNTED_DETAIL)
        result[table] = cov
    return result


def _table_line(table: str, cov: TableCoverage) -> str:
    parts = []
    for category in Category:
        n = cov.counts[category]
        if not n:
            continue
        text = f"{n} {category.value}"
        if category is Category.EXCLUDED and cov.reason:
            text += f" ({cov.reason})"
        parts.append(text)
    if cov.discarded:
        parts.append(f"{cov.discarded} discarded (step failed)")
    if cov.not_run:
        parts.append(f"{cov.not_run} not run")
    line = f"  {table}: {cov.total} fetched"
    return f"{line}; {', '.join(parts)}" if parts else line


def _unaccounted(
    report: Report, titles: Mapping[tuple[str, str], str]
) -> list[dict[str, str]]:
    return [
        {
            "record": item.source_record,
            "table": item.source_table,
            "title": titles.get((item.source_table, item.source_record), ""),
        }
        for item in report.items
        if item.kind is Kind.UNACCOUNTED
    ]


def lines(
    result: dict[str, TableCoverage],
    partial: bool,
    titles: Mapping[tuple[str, str], str],
    report: Report,
) -> list[str]:
    """The printed coverage (D5), without the summary's path line."""
    out = [f"coverage ({'partial' if partial else 'full'}):"]
    out += [_table_line(table, cov) for table, cov in result.items()]
    out += [
        f"unaccounted: {u['table']} {u['record']} {u['title']}".rstrip()
        for u in _unaccounted(report, titles)
    ]
    return out


UNKNOWN_FIELD_DETAIL = "not in airtable_schema.json"


def unknown_field_counts(
    records: Mapping[str, list[dict[str, Any]]],
    known: Mapping[str, frozenset[str]],
    checked: Sequence[str],
) -> dict[tuple[str, str], int]:
    """(table, field) -> how many fetched records hold a field the committed
    schema lacks, for the checked loaded tables (`known`'s keys), sorted."""
    counts: Counter[tuple[str, str]] = Counter()
    for table in checked:
        if table not in known:
            continue
        for r in records.get(table, []):
            counts.update((table, f) for f in r["fields"] if f not in known[table])
    return dict(sorted(counts.items()))


def unknown_fields(
    records: Mapping[str, list[dict[str, Any]]],
    known: Mapping[str, frozenset[str]],
    checked: Sequence[str],
    report: Report,
) -> None:
    """One informational UNKNOWN_FIELD item per (table, field) a fetched record
    holds and the committed schema does not list (D4)."""
    for (table, name), n in unknown_field_counts(records, known, checked).items():
        noun = "record" if n == 1 else "records"
        report.add(
            Kind.UNKNOWN_FIELD,
            table,
            "",
            target=name,
            detail=f"{UNKNOWN_FIELD_DETAIL}: {n} {noun}",
        )


def summary(
    result: dict[str, TableCoverage],
    *,
    fetched_at: datetime,
    partial: bool,
    only: list[str],
    allow_skips: bool,
    exit_status: int,
    failed_step: str | None,
    report: Report,
    titles: Mapping[tuple[str, str], str],
    images: bool,
    unknown: Mapping[tuple[str, str], int] | None = None,
) -> dict[str, Any]:
    """The coverage summary, D7's shape plus `images`: false for a
    --no-images run, which loaded no cover or label mark and so is no
    cutover record (final review I3). It holds counts, and record IDs and
    titles for unaccounted records only: no base ID, no DSN. `unknown` is
    unknown_field_counts' result."""
    unknown = unknown or {}
    return {
        "allow_skips": allow_skips,
        "exit_status": exit_status,
        "failed_step": failed_step,
        "fetched_at": fetched_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "images": images,
        "only": list(only),
        "partial": partial,
        "tables": {
            table: {
                "discarded": cov.discarded,
                "excluded": cov.counts[Category.EXCLUDED],
                "loaded": cov.counts[Category.LOADED],
                "not_run": cov.not_run,
                "reason": cov.reason,
                "reported": cov.counts[Category.REPORTED],
                "total": cov.total,
                "unaccounted": cov.counts[Category.UNACCOUNTED],
            }
            for table, cov in result.items()
        },
        "unaccounted": _unaccounted(report, titles),
        "unknown_fields": [
            {"field": name, "records": n, "table": table}
            for (table, name), n in unknown.items()
        ],
    }


def write_summary(directory: Path, stamp: str, summary: dict[str, Any]) -> Path:
    """Write <directory>/coverage-<stamp>.json, the stamp of the run's CSV."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"coverage-{stamp}.json"
    with path.open("x", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    return path

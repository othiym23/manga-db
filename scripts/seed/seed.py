"""Apply the reviewed seed files: classification and store layouts (design D13).

Upserts by natural key, makes the link rows of every シリーズ and section the
files name match the files exactly, and leaves rows they don't name alone.
シリーズ, 出版社 and 著作 are resolved, never created: a name that matches
nothing is reported as unresolved.
"""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psycopg

REPO = Path(__file__).resolve().parents[2]
DEFAULT_FILES = (
    REPO / "seed" / "classification.toml",
    REPO / "seed" / "store-layouts.toml",
)
# 付与_出所's value for the owner's own assignments (D13's "owner").
OWNER_SOURCE = "所有者"


@dataclass
class SeedReport:
    inserted: int = 0
    updated: int = 0
    removed: int = 0
    unresolved: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        out = [
            f"inserted {self.inserted}, updated {self.updated}, removed {self.removed}"
        ]
        out += [f"unresolved: {name}" for name in self.unresolved]
        return out


def load(path: Path) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def merge(*parts: dict) -> dict:
    """One data dict from several files: their top-level lists concatenated."""
    merged: dict[str, list] = {}
    for part in parts:
        for key, value in part.items():
            merged.setdefault(key, []).extend(value)
    return merged


def _term(entry: str | dict) -> dict:
    if isinstance(entry, str):
        return {"label": entry, "definition": None}
    return {"label": entry["label"], "definition": entry.get("definition")}


def _present(entry: dict, *keys: str) -> dict:
    """The optional columns the file gives: one it omits is left as it is."""
    return {k: entry[k] for k in keys if k in entry}


def check(data: dict) -> None:
    """Validate the data, raising ValueError on the first problem.

    A term is named by its label alone, so a label may be defined only once
    across the files' vocabularies, and every label used must be defined.
    """
    labels: set[str] = set()
    for vocab in data.get("vocabulary", []):
        for entry in vocab["terms"]:
            label = _term(entry)["label"]
            if label in labels:
                raise ValueError(f"統制語 {label!r} is defined twice")
            labels.add(label)
    used = [t for s in data.get("series_terms", []) for t in s["terms"]]
    used += [o["term"] for o in data.get("work_overrides", [])]
    for store in data.get("store", []):
        for section in store.get("section", []):
            used += section.get("terms", [])
    undefined = sorted(set(used) - labels)
    if undefined:
        raise ValueError(f"統制語 not defined in any vocabulary: {undefined}")


class _Seeder:
    def __init__(self, conn: psycopg.Connection, report: SeedReport):
        self.conn = conn
        self.report = report

    def one(self, sql: str, params: tuple = ()) -> Any:
        row = self.conn.execute(sql, params).fetchone()
        return None if row is None else row[0]

    def upsert(self, table: str, key: dict, values: dict) -> int:
        """Insert or update one row by natural key; return its id. Counts an
        update only when a value differs."""
        where = " AND ".join(f'"{c}" IS NOT DISTINCT FROM %s' for c in key)
        cols = list(values)
        row = self.conn.execute(
            f"SELECT id, {', '.join(f'"{c}"' for c in cols) or '1'}"
            f' FROM "{table}" WHERE {where}',
            tuple(key.values()),
        ).fetchone()
        if row is None:
            allcols = {**key, **values}
            names = ", ".join(f'"{c}"' for c in allcols)
            marks = ", ".join(["%s"] * len(allcols))
            self.report.inserted += 1
            return self.one(
                f'INSERT INTO "{table}" ({names}) VALUES ({marks}) RETURNING id',
                tuple(allcols.values()),
            )
        if cols and tuple(row[1:]) != tuple(values.values()):
            sets = ", ".join(f'"{c}" = %s' for c in cols)
            self.conn.execute(
                f'UPDATE "{table}" SET {sets} WHERE id = %s',
                (*values.values(), row[0]),
            )
            self.report.updated += 1
        return row[0]

    def match_links(
        self,
        table: str,
        owner_col: str,
        owner_id: int,
        other_col: str,
        wanted: dict[int, dict],
        scope: list[int] | None,
    ) -> None:
        """Make owner_id's links in table be exactly wanted (other id -> extra
        column values). With scope, only links to those other ids are
        removed: links to terms of vocabularies the files don't name stay."""
        have = {
            r[0]
            for r in self.conn.execute(
                f'SELECT "{other_col}" FROM "{table}" WHERE "{owner_col}" = %s',
                (owner_id,),
            )
        }
        for other in sorted(have - set(wanted)):
            if scope is not None and other not in scope:
                continue
            self.conn.execute(
                f'DELETE FROM "{table}" WHERE "{owner_col}" = %s'
                f' AND "{other_col}" = %s',
                (owner_id, other),
            )
            self.report.removed += 1
        for other in sorted(set(wanted) - have):
            extra = wanted[other]
            cols = [owner_col, other_col, *extra]
            self.conn.execute(
                f'INSERT INTO "{table}" ({", ".join(f'"{c}"' for c in cols)})'
                f" VALUES ({', '.join(['%s'] * len(cols))})",
                (owner_id, other, *extra.values()),
            )
            self.report.inserted += 1

    def section_id(self, store_id: int, floor_label: str, name: str) -> int | None:
        return self.one(
            "SELECT id FROM 小売店_売場"
            " WHERE 小売店_id = %s AND floor_label = %s AND name = %s",
            (store_id, floor_label, name),
        )

    def rename_section(self, store_id: int, title: str, section: dict) -> None:
        """With renamed_from = [floor_label, name], move that section to the
        file's floor_label and name in place, keeping its id and links. Once
        done, the old key is gone and this does nothing."""
        if "renamed_from" not in section:
            return
        old_floor, old_name = section["renamed_from"]
        old_id = self.section_id(store_id, old_floor, old_name)
        if old_id is None:
            return
        new = (section["floor_label"], section["name"])
        if self.section_id(store_id, *new) is not None:
            raise ValueError(
                f"{title}: section {old_floor} {old_name} is renamed_from, but"
                f" {new[0]} {new[1]} already exists; remove one of them first"
            )
        self.conn.execute(
            "UPDATE 小売店_売場 SET floor_label = %s, name = %s, display_order = %s"
            " WHERE id = %s",
            (*new, section["display_order"], old_id),
        )
        self.report.updated += 1

    def check_positions(self, store_id: int, store: dict) -> None:
        """Name the section in the way when the file's display_order collides
        with one it doesn't name (the deferred unique key would only say a
        position is taken)."""
        named = {(x["floor_label"], x["name"]) for x in store.get("section", [])}
        rows = self.conn.execute(
            "SELECT floor_label, name, display_order FROM 小売店_売場"
            " WHERE 小売店_id = %s AND display_order IN ("
            "  SELECT display_order FROM 小売店_売場 WHERE 小売店_id = %s"
            "  GROUP BY display_order HAVING count(*) > 1)"
            " ORDER BY display_order, floor_label, name",
            (store_id, store_id),
        ).fetchall()
        for floor, name, order in rows:
            if (floor, name) not in named:
                raise ValueError(
                    f"display_order {order} is held by {store['english_name']} {floor}"
                    f" {name}, a section the file doesn't name: give the file's"
                    " section another position, or name that section"
                )

    def series(self, publisher: str, name: str) -> int | None:
        sid = self.one(
            "SELECT s.id FROM シリーズ s JOIN 出版社 p ON p.id = s.出版社_id"
            " WHERE p.native_name = %s AND s.name = %s",
            (publisher, name),
        )
        if sid is None:
            missing = f"シリーズ {publisher}/{name}"
            if missing not in self.report.unresolved:
                self.report.unresolved.append(missing)
        return sid


def apply(conn: psycopg.Connection, data: dict, dry_run: bool) -> SeedReport:
    """Apply data in one transaction; commit it, or roll back on dry_run."""
    check(data)
    report = SeedReport()
    s = _Seeder(conn, report)
    try:
        conn.execute('SET CONSTRAINTS "小売店_売場_display_order_key" DEFERRED')
        term_ids: dict[str, tuple[int, str]] = {}
        for vocab in data.get("vocabulary", []):
            vid = s.upsert(
                "vocabulary",
                {"maintainer": vocab["maintainer"], "name": vocab["name"]},
                {
                    "authority_level": vocab["authority_level"],
                    "role": vocab["role"],
                    "source_url": vocab.get("source_url"),
                    "version": vocab.get("version"),
                    "retrieved_on": vocab.get("retrieved_on"),
                    "notes": vocab.get("notes"),
                },
            )
            for entry in vocab["terms"]:
                term = _term(entry)
                tid = s.upsert(
                    "統制語",
                    {"vocabulary_id": vid, "label": term["label"]},
                    {"role": vocab["role"], "definition": term["definition"]},
                )
                term_ids[term["label"]] = (tid, vocab["role"])
        scope = [tid for tid, _ in term_ids.values()]

        for entry in data.get("series_terms", []):
            sid = s.series(entry["publisher"], entry["series"])
            if sid is not None:
                wanted = {term_ids[t][0]: {} for t in entry["terms"]}
                s.match_links(
                    "シリーズ_統制語", "シリーズ_id", sid, "統制語_id", wanted, scope
                )

        for o in data.get("work_overrides", []):
            wid = s.one(
                "SELECT id FROM 著作 WHERE 典拠形アクセス・ポイント = %s",
                (o["access_point"],),
            )
            if wid is None:
                report.unresolved.append(f"著作 {o['access_point']}")
                continue
            s.upsert(
                "付与",
                {
                    "統制語_id": term_ids[o["term"]][0],
                    "著作_id": wid,
                    "巻_id": None,
                    "source": OWNER_SOURCE,
                },
                {"excluded": o.get("excluded", False), **_present(o, "notes")},
            )

        for store in data.get("store", []):
            store_id = s.upsert(
                "小売店",
                {
                    "english_name": store["english_name"],
                    "store_location": store.get("store_location"),
                },
                _present(
                    store,
                    "japanese_name",
                    "homepage_url",
                    "country",
                    "time_zone",
                    "notes",
                ),
            )
            for section in store.get("section", []):
                s.rename_section(store_id, store["english_name"], section)
                sec_id = s.upsert(
                    "小売店_売場",
                    {
                        "小売店_id": store_id,
                        "floor_label": section["floor_label"],
                        "name": section["name"],
                    },
                    {"display_order": section["display_order"]},
                )
                wanted = {
                    term_ids[t][0]: {"role": term_ids[t][1]}
                    for t in section.get("terms", [])
                }
                s.match_links(
                    "売場_統制語", "売場_id", sec_id, "統制語_id", wanted, scope
                )
                series_ids = (s.series(p, n) for p, n in section.get("series", []))
                wanted = {sid: {} for sid in series_ids if sid is not None}
                s.match_links(
                    "売場_シリーズ", "売場_id", sec_id, "シリーズ_id", wanted, None
                )
            s.check_positions(store_id, store)
        conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
    except BaseException:
        conn.rollback()
        raise
    if dry_run:
        conn.rollback()
    else:
        conn.commit()
    return report

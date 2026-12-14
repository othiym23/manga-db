"""The one-off access-point repair (design D11)."""

import argparse
import csv
import importlib.util
from pathlib import Path

import dotenv
import psycopg
import pytest

import repair_access_points as rap
import tests.load.test_works as tw

LOAD = Path(__file__).resolve().parents[2] / "scripts" / "load"
AP = "典拠形アクセス・ポイント"
WORKS = f'SELECT title, "{AP}" FROM "著作" ORDER BY title, id'
EXPRESSIONS = f'SELECT "{AP}" FROM "表現形" ORDER BY 1'


@pytest.fixture
def cli():
    spec = importlib.util.spec_from_file_location("load_cli", LOAD / "__main__.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build(dsn):
    """An anthology, a parent with an owner-linked child, and a plain 作品,
    loaded; returns the records. Every 著作 and 表現形 access point is then
    forced to a guest form, as an earlier loader left them."""
    anthology = tw.work("1", "アン", アンソロジー=True)
    parent = tw.work("2", "親")
    child = tw.work("3", "子", 関連作品=[parent["id"]], 関連の種類="続編")
    plain = tw.work("4", "普通")
    works = [anthology, parent, child, plain]
    vols = [tw.manga(f"V{w['id'][-1]}", w["id"], 1) for w in works]
    # a novel 著作 has no アンソロジー value of its own to read
    novels = [tw.book("B1", plain["id"], "小説 X １", 1, (tw.YAMADA,))]
    records = tw.all_records(works, vols, novels, tw.SAMPLE_PEOPLE)
    tw.run(dsn, records)
    guest(dsn)
    return records


def guest(dsn, tail="''"):
    with psycopg.connect(dsn) as conn:
        conn.execute(f'UPDATE "著作" SET "{AP}" = \'旧. \' || title || {tail}')
        conn.execute(
            f'UPDATE "表現形" e SET "{AP}" = w."{AP}" || \'. 日本語\' '
            'FROM "著作" w WHERE w.id = e."著作_id"'
        )


def repairs(dsn, records):
    with psycopg.connect(dsn) as conn:
        return rap.plan_repairs(conn, records)


def apply(dsn, found):
    with psycopg.connect(dsn) as conn:
        n = rap.apply_repairs(conn, found)
        conn.commit()
    return n


@pytest.mark.docker
def test_dry_run_lists_groups_and_writes_nothing(
    migrated_db, tmp_path, monkeypatch, capsys
):
    records = build(migrated_db)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOAD_DSN", migrated_db)
    monkeypatch.setenv("AIRTABLE_PAT", "pat")
    monkeypatch.setenv("BASE_ID", "app")
    # 普通 and its novel are loaded but gone from the fetched 作品: listed, as "-"
    fetched = {**records, "作品": records["作品"][:3]}
    monkeypatch.setattr(rap.source, "fetch", lambda api, base, tables: fetched)
    before = tw.rows(migrated_db, WORKS) + tw.rows(migrated_db, EXPRESSIONS)

    assert rap.run(argparse.Namespace(apply=False)) == 0

    out = capsys.readouterr().out
    assert "旧. アン" in out and "アン" in out and "旧. 普通" in out
    assert tw.rows(migrated_db, WORKS) + tw.rows(migrated_db, EXPRESSIONS) == before
    (path,) = (tmp_path / "data" / "review").glob("access-points-*.csv")
    rows = list(csv.reader(path.open(encoding="utf-8")))
    assert rows[0] == ["id", "group", "old", "new", "target"]
    # a row per 著作 and a row per 表現形 under it
    assert [(r[1], r[4]) for r in rows[1:]].count(("A", "表現形")) == 1
    assert [(r[1], r[4]) for r in rows[1:]].count(("A", "著作")) == 1
    assert {r[1] for r in rows[1:]} == {"A", "B", "C", "-"}
    assert sorted(r[2] for r in rows[1:] if r[1] == "-") == ["旧. 小説 X", "旧. 普通"]
    assert "- 2 (loaded, not in today's plan" in out


@pytest.mark.docker
def test_apply_rewrites_anthology_and_parent(migrated_db):
    records = build(migrated_db)
    found = repairs(migrated_db, records)
    assert {(r.group, r.old, r.new) for r in found if r.group != "C"} == {
        ("A", "旧. アン", "アン"),
        ("B", "旧. 親", "山田太郎. 親"),
    }
    assert apply(migrated_db, found) == 4  # two 著作 and their 表現形
    assert tw.rows(migrated_db, WORKS) == [
        ("アン", "アン"),
        ("子", "旧. 子"),
        ("小説 X", "旧. 小説 X"),
        ("普通", "旧. 普通"),
        ("親", "山田太郎. 親"),
    ]
    assert tw.rows(migrated_db, EXPRESSIONS) == [
        ("アン. 日本語",),
        ("山田太郎. 親. 日本語",),
        ("旧. 子. 日本語",),
        ("旧. 小説 X. 日本語",),
        ("旧. 普通. 日本語",),
    ]


@pytest.mark.docker
def test_group_c_is_never_written(migrated_db):
    records = build(migrated_db)
    found = repairs(migrated_db, records)
    assert sorted(r.old for r in found if r.group == "C") == [
        "旧. 子",
        "旧. 小説 X",
        "旧. 普通",
    ]
    apply(migrated_db, found)
    after = dict(tw.rows(migrated_db, WORKS))
    assert after["子"] == "旧. 子" and after["普通"] == "旧. 普通"


@pytest.mark.docker
def test_rewrite_gets_qualifier_on_collision(migrated_db):
    # two anthologies with one title: T and T (2), never T (2) (2) (F7)
    one = tw.work("1", "T", アンソロジー=True)
    two = tw.work("2", "T", アンソロジー=True)
    records = tw.all_records(
        [one, two],
        [tw.manga("V1", one["id"], 1), tw.manga("V2", two["id"], 1)],
        (),
        tw.SAMPLE_PEOPLE,
    )
    tw.run(migrated_db, records)
    guest(migrated_db, "id::text")
    apply(migrated_db, repairs(migrated_db, records))
    assert tw.rows(migrated_db, WORKS) == [("T", "T"), ("T", "T (2)")]
    assert tw.rows(migrated_db, EXPRESSIONS) == [("T (2). 日本語",), ("T. 日本語",)]


@pytest.mark.docker
def test_unique_violation_exits_1_and_writes_nothing(
    migrated_db, tmp_path, monkeypatch, capsys
):
    records = build(migrated_db)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOAD_DSN", migrated_db)
    monkeypatch.setenv("AIRTABLE_PAT", "pat")
    monkeypatch.setenv("BASE_ID", "app")
    monkeypatch.setattr(rap.source, "fetch", lambda api, base, tables: records)
    (anthology,) = tw.rows(migrated_db, "SELECT id FROM \"著作\" WHERE title = 'アン'")
    # a rewrite onto a group C point: the placeholder pass has run by then
    bad = rap.Repair(anthology[0], "A", "旧. アン", "旧. 普通", ())
    monkeypatch.setattr(rap, "plan_repairs", lambda conn, recs: [bad])
    before = tw.rows(migrated_db, WORKS) + tw.rows(migrated_db, EXPRESSIONS)

    assert rap.run(argparse.Namespace(apply=True)) == 1

    assert "旧. 普通" in capsys.readouterr().err
    assert tw.rows(migrated_db, WORKS) + tw.rows(migrated_db, EXPRESSIONS) == before


@pytest.mark.docker
def test_apply_twice_writes_nothing(migrated_db):
    records = build(migrated_db)
    apply(migrated_db, repairs(migrated_db, records))
    again = repairs(migrated_db, records)
    assert [r for r in again if r.group != "C"] == []
    assert apply(migrated_db, again) == 0


def test_cli_requires_load_dsn(cli, monkeypatch, capsys):
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.delenv("LOAD_DSN", raising=False)
    assert cli.main(["access-points"]) == 2
    assert "LOAD_DSN is required" in capsys.readouterr().err

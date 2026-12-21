"""Matching records to followed series' runs (design D2, spec ingestion/discovery).

classify is pure and tested with hand-built Runs; load_runs and
load_known_isbns run against the migrated database (Docker)."""

from datetime import date

import psycopg
import pytest

import ndl
import search
import series
from oai import Record
from report import Report
from series import Run

I1 = "9784088820798"
I2 = "9784088854083"
I3 = "9784088835037"


def run(edition_type="単行本", volumes=("1", "2", "3", "4", "5", "6", "7"), **kw):
    fields = dict(
        expression_id=1,
        edition_type=edition_type,
        work_title="冷たくて 柔らか",
        volumes=frozenset(volumes),
        latest_manifestation_id=10,
        publisher_id=1,
        publisher_name="講談社",
        adult=False,
        series_ids=(5,),
    )
    fields["publisher_names"] = (kw.get("publisher_name", "講談社"),)
    fields["edition_types"] = frozenset({kw.get("edition_type", edition_type)})
    # Unless a test says otherwise, every held 巻 still awaits its ISBN.
    fields["volumes_awaiting_isbn"] = frozenset(kw.get("volumes", volumes))
    return Run(**{**fields, **kw})


def record(title="冷たくて 柔らか 8", isbns=(I1,), publisher="講談社", **kw):
    fields = dict(
        title=title,
        volume=None,
        publisher=publisher,
        isbns=frozenset(isbns),
        edition=None,
    )
    return Record(**{**fields, **kw})


NAMES = [(1, "講談社"), (1, "ＫＡＤＯＫＡＷＡ"), (2, "集英社")]


def classify(rec, runs=None, known=(), seen=(), names=NAMES):
    return series.classify(
        rec, [run()] if runs is None else runs, set(known), set(seen), names
    )


def test_create_new_volume():
    out = classify(record())
    assert (out.kind, out.volume, out.isbn) == ("create", "8", I1)
    assert out.run == run()


def test_fullwidth_title_matches():
    out = classify(record("冷たくて　柔らか　８"))
    assert (out.kind, out.volume) == ("create", "8")


def test_other_publisher_unmatched():
    assert classify(record(publisher="集英社")).kind == "unmatched"


def test_linked_variant_creates():
    runs = [run(publisher_names=("講談社", "ＫＡＤＯＫＡＷＡ"))]
    out = classify(record(publisher="ＫＡＤＯＫＡＷＡ"), runs)
    assert (out.kind, out.volume) == ("create", "8")


def test_unknown_publisher_is_variant():
    out = classify(record(publisher="未知出版"), [run(publisher_names=("集英社",))])
    assert (out.kind, out.suggested) == ("variant", 1)
    # several 出版社 among the title-matched runs: no suggestion
    runs = [run(), run("新装版", publisher_id=2, publisher_names=("集英社",))]
    out = classify(record(publisher="未知出版"), runs)
    assert (out.kind, out.suggested) == ("variant", None)


def test_unreadable_title_is_no_variant():
    # A title that names the work but no readable 巻 (M3) is not evidence of a
    # new name for a followed series' publisher: nothing to record.
    rec = record("冷たくて 柔らか", publisher="未知出版", volume="完結編")
    assert classify(rec, [run(publisher_names=("集英社",))]).kind == "unmatched"


def test_other_house_is_unmatched():
    # 集英社's own name is in the view: another publisher, not a variant
    assert classify(record(publisher="集英社")).kind == "unmatched"


def test_other_work_unmatched():
    assert classify(record("冷たくて 柔らか 外伝")).kind == "unmatched"


def test_isbn_on_manifestation_is_known():
    assert classify(record(), known={I1}).kind == "known-isbn"


def test_seen_isbn_is_seen():
    assert classify(record(), seen={I1}).kind == "seen"


def test_existing_volume_awaiting_isbn():
    out = classify(record("冷たくて 柔らか 05"))
    assert (out.kind, out.volume) == ("known-awaiting-isbn", "5")


def test_special_edition_of_existing_volume_review():
    out = classify(record("冷たくて 柔らか 5", edition="特装版"))
    assert (out.kind, out.volume) == ("review", "5")
    assert "special edition of an existing volume" in out.detail
    assert "特装版" in out.detail


def test_another_isbn_for_existing_volume_review():
    # 巻 5 is held, but every 体現形 of it already has an ISBN
    out = classify(
        record("冷たくて 柔らか 5"), [run(volumes_awaiting_isbn=frozenset())]
    )
    assert (out.kind, out.volume) == ("review", "5")
    assert "another ISBN for an existing volume" in out.detail


def test_special_edition_review():
    out = classify(record(edition="特装版"))
    assert out.kind == "review"
    assert "特装版" in out.detail


def test_unreadable_volume_review():
    out = classify(record("冷たくて 柔らか 上"))
    assert (out.kind, out.detail) == (
        "review",
        "the title gives no readable volume",
    )


def test_several_runs_without_marker_review():
    runs = [run(), run("新装版")]
    assert classify(record(), runs).kind == "review"


def test_marker_selects_run():
    shinso = run("新装版", volumes=("1",))
    out = classify(record("新装版 冷たくて 柔らか 2"), [run(), shinso])
    assert (out.kind, out.run) == ("create", shinso)


def test_marker_for_missing_run_review():
    assert classify(record("文庫版 冷たくて 柔らか 2")).kind == "review"


def test_shinpan_marker_names_no_run_review():
    # 新版 is no edition_type: review, even with a 新装版 run to hand
    for runs in ([run("新装版", volumes=("1",))], [run()]):
        out = classify(record("冷たくて 柔らか 2 新版"), runs)
        assert out.kind == "review"
        assert "新版" in out.detail
        assert "no edition run" in out.detail


def test_mixed_publisher_runs_without_marker_review():
    both = frozenset({"単行本", "新装版"})
    shinso = run("新装版", publisher_name="集英社", edition_types=both)
    out = classify(record(publisher="集英社"), [shinso])
    assert out.kind == "review"
    assert "several edition runs" in out.detail


def test_run_with_volumes_but_no_manifestation_counts_as_run():
    # the 単行本 run has 巻 but no 体現形, so only the 新装版 run is loaded
    only = run("新装版", edition_types=frozenset({"単行本", "新装版"}))
    assert classify(record(), [only]).kind == "review"


def test_sequel_title_digit_is_other():
    work = run(work_title="ガールズ")
    assert classify(record("ガールズ2 3"), [work]).kind == "unmatched"
    out = classify(record("ガールズ 23"), [work])
    assert (out.kind, out.volume) == ("create", "23")


def test_volume_with_kan_in_run_is_known():
    out = classify(record("冷たくて 柔らか 8"), [run(volumes=("第8巻",))])
    assert out.kind == "known-awaiting-isbn"


def test_record_without_isbn_is_counted_not_created():
    assert classify(record(isbns=())).kind == "no-isbn"


def test_unmatched_comes_before_no_isbn():
    assert classify(record(isbns=(), publisher="集英社")).kind == "unmatched"


# --- database ---------------------------------------------------------------


def exe(conn, sql, *args):
    return conn.execute(sql, args).fetchone()


def pub(conn, name="講談社"):
    return exe(
        conn,
        'INSERT INTO "出版社" (native_name, english_name) VALUES (%s, %s) RETURNING id',
        name,
        name + "-en",
    )[0]


def expression(conn, title, status="連載中", language="ja"):
    w = exe(
        conn,
        'INSERT INTO "著作" (title, "連載状況", "典拠形アクセス・ポイント") '
        "VALUES (%s, %s, %s) RETURNING id",
        title,
        status,
        title,
    )[0]
    return exe(
        conn,
        'INSERT INTO "表現形" ("著作_id", language, "典拠形アクセス・ポイント") '
        "VALUES (%s, %s, %s) RETURNING id",
        w,
        language,
        title + language,
    )[0]


def run_row(conn, expr, edition):
    conn.execute(
        'INSERT INTO edition_run ("表現形_id", edition_type) VALUES (%s, %s) '
        "ON CONFLICT DO NOTHING",
        (expr, edition),
    )


def volume(conn, expr, vol, publisher, released=None, edition="単行本", isbn=None):
    run_row(conn, expr, edition)
    k = exe(
        conn,
        'INSERT INTO "巻" ("表現形_id", edition_type, "巻次") '
        "VALUES (%s, %s, %s) RETURNING id",
        expr,
        edition,
        vol,
    )[0]
    return exe(
        conn,
        'INSERT INTO "体現形" ("巻_id", "キャリア種別", isbn, "出版社_id", '
        'release_date, "版表示") VALUES (%s, %s, %s, %s, %s, %s) RETURNING id',
        k,
        "冊子",
        isbn,
        publisher,
        released,
        "通常版",
    )[0]


@pytest.fixture
def conn(migrated_db):
    with psycopg.connect(migrated_db) as c:
        yield c


def test_load_runs_latest_by_release_date(conn):
    p, q = pub(conn), pub(conn, "小学館")
    e = expression(conn, "冷たくて 柔らか")
    volume(conn, e, "10", p, date(2026, 1, 1))
    newest = volume(conn, e, "2", q, date(2026, 6, 1))  # later date beats volume
    volume(conn, e, "9", p, None)  # null date sorts last
    (found,) = series.load_runs(conn)
    assert found.latest_manifestation_id == newest
    assert (found.publisher_id, found.publisher_name) == (q, "小学館")
    assert found.volumes == {"10", "2", "9"}
    assert (found.expression_id, found.edition_type) == (e, "単行本")
    assert found.work_title == "冷たくて 柔らか"
    assert found.adult is False
    assert found.publisher_names == ("小学館",)


def test_load_runs_same_date_breaks_on_natural_sort(conn):
    p = pub(conn)
    e = expression(conn, "X")
    d = date(2026, 1, 1)
    top = volume(conn, e, "25.10", p, d)
    volume(conn, e, "25.2", p, d)
    (found,) = series.load_runs(conn)
    assert found.latest_manifestation_id == top  # 25.10 sorts after 25.2


def test_load_runs_normalizes_volumes_and_groups_editions(conn):
    p = pub(conn)
    e = expression(conn, "X")
    volume(conn, e, "08", p, date(2026, 1, 1))
    volume(conn, e, "1", p, date(2026, 1, 1), edition="新装版")
    runs = {r.edition_type: r for r in series.load_runs(conn)}
    assert runs["単行本"].volumes == {"8"}
    assert set(runs) == {"単行本", "新装版"}
    assert runs["単行本"].edition_types == {"単行本", "新装版"}


def test_load_runs_counts_other_publishers_and_empty_runs(conn):
    a, b = pub(conn), pub(conn, "集英社")
    e = expression(conn, "X")
    volume(conn, e, "1", a)
    volume(conn, e, "1", b, edition="新装版")
    run_row(conn, e, "文庫版")
    conn.execute(
        'INSERT INTO "巻" ("表現形_id", edition_type, "巻次") '
        "VALUES (%s, '文庫版', '第1巻')",
        (e,),
    )
    found = series.load_runs(conn)
    assert {r.edition_type for r in found} == {"単行本", "新装版"}  # no 体現形: no Run
    assert all(r.edition_types == {"単行本", "新装版", "文庫版"} for r in found)


def test_load_runs_volumes_awaiting_isbn(conn):
    p = pub(conn)
    e = expression(conn, "X")
    volume(conn, e, "08", p)  # no ISBN
    volume(conn, e, "第9巻", p, isbn="9784088820798")
    (found,) = series.load_runs(conn)
    assert found.volumes == {"8", "9"}
    assert found.volumes_awaiting_isbn == {"8"}


def test_load_runs_normalizes_kan_volumes(conn):
    p = pub(conn)
    volume(conn, expression(conn, "X"), "第8巻", p)
    (found,) = series.load_runs(conn)
    assert found.volumes == {"8"}


def test_load_runs_excludes_completed(conn):
    p = pub(conn)
    for status in ("完結", "打ち切り"):
        volume(conn, expression(conn, status, status), "1", p)
    live = expression(conn, "休載中", "休載")
    volume(conn, live, "1", p)
    # a non-Japanese edition of a followed work is not a run either
    volume(conn, expression(conn, "Eng", language="en"), "1", p)
    assert [r.expression_id for r in series.load_runs(conn)] == [live]


def test_magazine_issues_are_not_a_run(conn):
    # shop-magazines D15: a magazine's ISBN-less issues would otherwise be a
    # followed run, each issue looked up at NDL on every worker run.
    # The same holds for every other query that sends NDL requests for an
    # ISBN-less 体現形 or a followed 著作: ndl._SELECT (the worker's ISBN
    # lookup, and load:isbn) and search._FOLLOWED (the monthly title search).
    p = pub(conn)
    series_expr = expression(conn, "X")
    book = volume(conn, series_expr, "1", p)  # no ISBN: awaiting one
    magazine = expression(conn, "コミック百合姫")
    conn.execute(
        'INSERT INTO magazine_details ("著作_id") '
        'SELECT "著作_id" FROM "表現形" WHERE id = %s',
        (magazine,),
    )
    issue = volume(conn, magazine, "2026年4月号", p, date(2026, 2, 18), edition="雑誌")
    (found,) = series.load_runs(conn)
    assert (found.expression_id, found.volumes_awaiting_isbn) == (series_expr, {"1"})
    assert magazine not in {r[0] for r in conn.execute(series._VOLUMES)}
    looked_up = {r[0] for r in conn.execute(ndl._SELECT.format(recent=""))}
    assert book in looked_up and issue not in looked_up
    assert search.ensure_sources(conn, Report()) == 1
    sourced = conn.execute('SELECT "表現形_id" FROM discovery_source').fetchall()
    assert sourced == [(series_expr,)]


def test_series_without_manifestation_has_no_run(conn):
    e = expression(conn, "X")
    run_row(conn, e, "単行本")
    exe(
        conn,
        'INSERT INTO "巻" ("表現形_id", edition_type, "巻次") '
        "VALUES (%s, '単行本', '1') RETURNING id",
        e,
    )
    assert series.load_runs(conn) == []


def test_load_runs_series_and_adult(conn):
    p = pub(conn)
    e = expression(conn, "X")
    t = volume(conn, e, "1", p)
    conn.execute('UPDATE "体現形" SET "成年コミック" = true WHERE id = %s', (t,))
    sid = exe(
        conn,
        'INSERT INTO "シリーズ" ("出版社_id", name) VALUES (%s, %s) RETURNING id',
        p,
        "a",
    )[0]
    conn.execute(
        'INSERT INTO "体現形_シリーズ" ("体現形_id", "シリーズ_id") VALUES (%s, %s)',
        (t, sid),
    )
    (found,) = series.load_runs(conn)
    assert found.adult is True
    assert found.series_ids == (sid,)


def test_load_known_isbns(conn):
    p = pub(conn)
    volume(conn, expression(conn, "X"), "1", p, isbn=I1)
    volume(conn, expression(conn, "Y"), "1", p)
    conn.execute(
        "INSERT INTO seen_identifier (source_kind, identifier) VALUES "
        "('ndl_search', %s), ('openbd', %s)",
        (I2, I3),
    )
    assert series.load_known_isbns(conn) == ({I1}, {I2})


def test_subtitled_record_of_a_followed_run_is_created():
    out = classify(record("冷たくて 柔らか : A Cold Soft Tale", volume="8"))
    assert (out.kind, out.volume, out.isbn) == ("create", "8", I1)


def test_spinoff_subtitle_goes_to_review_with_its_text():
    out = classify(record("冷たくて 柔らか : 外伝", volume="8"))
    assert out.kind == "review"
    assert out.detail == "subtitle suggests a spin-off: 外伝"

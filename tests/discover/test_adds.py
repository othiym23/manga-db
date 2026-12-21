"""The add processor (#83; design D7; spec catalog/volume-drafts), connected as
discovery_worker so apply_add, keep_add and the grants are exercised. A stub
client answers from live NDL fixtures (fixtures/README.md): no test calls NDL.
Needs Docker."""

import dataclasses
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest

import adds
import locks
import ndl
from report import Kind, Report
from tests.discover.conftest import worker_dsn

FIXTURES = Path(__file__).parent / "fixtures"
ONESHOT = "9784088448398"  # 環と周, 集英社, no volume
WANTED = "9784785980597"  # サチとユーカ 3, 少年画報社
NOTFOUND = "9791000000008"  # totalResults 0


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def fixture_ndl(name: str) -> bytes:
    """A stored live NDL reply of the loader tests (tests/load/fixtures/ndl)."""
    return (FIXTURES.parent.parent / "load" / "fixtures" / "ndl" / name).read_bytes()


class StubClient:
    """Answers isbn_search from replies: fixture bytes (parsed), a list of
    candidates, None (no reply), or an exception to raise."""

    stopped = None  # never stopped by a wait

    def __init__(self, replies):
        self.replies, self.calls = replies, []

    def isbn_search(self, isbn):
        self.calls.append(isbn)
        reply = self.replies[isbn]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, bytes):
            return ndl.parse(reply)
        return reply


def q(dsn, sql, params=()):
    with psycopg.connect(dsn, autocommit=True) as c:
        cur = c.execute(sql, params)
        return cur.fetchall() if cur.description else None


def publisher(dsn, name):
    return q(
        dsn,
        'INSERT INTO "出版社" (native_name, english_name) VALUES (%s, %s) RETURNING id',
        (name, name),
    )[0][0]


def work(dsn, title, ap):
    """A 著作 with its ja 表現形; returns (著作 id, 表現形 id)."""
    wid = q(
        dsn,
        'INSERT INTO "著作" (title, "典拠形アクセス・ポイント") VALUES (%s, %s) '
        "RETURNING id",
        (title, ap),
    )[0][0]
    eid = q(
        dsn,
        'INSERT INTO "表現形" ("著作_id", language, is_original, '
        "\"典拠形アクセス・ポイント\") VALUES (%s, 'ja', true, %s) RETURNING id",
        (wid, f"{ap}. 日本語"),
    )[0][0]
    return wid, eid


def volume(dsn, eid, pid, number, isbn=None, edition_type="単行本"):
    """A 巻 of that run (made unless it exists) with one 通常版 体現形; returns
    the 体現形 id."""
    q(
        dsn,
        'INSERT INTO edition_run ("表現形_id", edition_type) VALUES (%s, %s) '
        "ON CONFLICT DO NOTHING",
        (eid, edition_type),
    )
    kid = q(
        dsn,
        'INSERT INTO "巻" ("表現形_id", edition_type, "巻次") VALUES (%s, %s, %s) '
        'ON CONFLICT ("表現形_id", edition_type, "巻次") DO UPDATE '
        'SET "巻次" = excluded."巻次" RETURNING id',
        (eid, edition_type, number),
    )[0][0]
    return q(
        dsn,
        'INSERT INTO "体現形" ("巻_id", "キャリア種別", isbn, "版表示", "出版社_id") '
        "VALUES (%s, '冊子', %s, '通常版', %s) RETURNING id",
        (kid, isbn, pid),
    )[0][0]


def runs(dsn, eid):
    """{edition_type: [巻次, …]} of the 表現形's 巻."""
    out: dict[str, list[str]] = {}
    for edition, number in q(
        dsn,
        'SELECT edition_type::text, "巻次" FROM "巻" WHERE "表現形_id" = %s '
        'ORDER BY edition_type, "巻次"',
        (eid,),
    ):
        out.setdefault(edition, []).append(number)
    return out


def link(dsn, name, pid):
    """The variant name, recorded and linked to the 出版社 as the owner would."""
    vid = q(dsn, "SELECT record_publisher_variant(%s) ->> 'id'", (name,))[0][0]
    q(dsn, "SELECT link_publisher_variant(%s, %s)", (int(vid), pid))


def variant(dsn, name):
    """(linked 出版社, suggested 出版社) of the variant, or None for none."""
    rows = q(
        dsn,
        'SELECT l."出版社_id", s."出版社_id" FROM publisher_variant AS v '
        "LEFT JOIN publisher_variant_link AS l ON l.variant_id = v.id "
        "LEFT JOIN publisher_variant_suggestion AS s ON s.variant_id = v.id "
        "WHERE v.name = %s",
        (name,),
    )
    return rows[0] if rows else None


def kept_variant(dsn, add_id):
    return q(dsn, "SELECT variant FROM shop_add_state WHERE shop_add_id = %s", (add_id,))[0][0]  # fmt: skip


def warnings(dsn, add_id):
    return q(
        dsn,
        "SELECT kind, detail FROM shop_add_warning WHERE shop_add_id = %s",
        (add_id,),
    )


def label(dsn, pid, name, tid=None):
    """A シリーズ of the 出版社, printed on the 体現形 tid when given."""
    sid = q(
        dsn,
        'INSERT INTO "シリーズ" ("出版社_id", name) VALUES (%s, %s) RETURNING id',
        (pid, name),
    )[0][0]
    if tid is not None:
        q(
            dsn,
            'INSERT INTO "体現形_シリーズ" ("体現形_id", "シリーズ_id") VALUES (%s, %s)',
            (tid, sid),
        )
    return sid


def add(dsn, isbn=None, title=None):
    return q(
        dsn,
        "INSERT INTO shop_add (op_id, isbn, title) "
        "VALUES (gen_random_uuid(), %s, %s) RETURNING id",
        (isbn, title),
    )[0][0]


def op(dsn, add_id):
    return q(dsn, "SELECT op_id FROM shop_add WHERE id = %s", (add_id,))[0][0]


def state(dsn, add_id):
    return q(
        dsn,
        "SELECT state, reason::text, detail FROM shop_add_state WHERE shop_add_id = %s",
        (add_id,),
    )[0]


def counts(dsn):
    return q(
        dsn,
        'SELECT (SELECT count(*) FROM "著作"), (SELECT count(*) FROM "巻"), '
        '(SELECT count(*) FROM "体現形"), (SELECT count(*) FROM "個別資料")',
    )[0]


@pytest.fixture
def worker(migrated_db):
    return worker_dsn(migrated_db)


@pytest.fixture
def db(migrated_db, worker):
    """(postgres DSN, discovery_worker connection)."""
    with psycopg.connect(worker) as conn:
        yield migrated_db, conn


def settle(conn, client, add_id, report=None):
    """Settle one due add by id, as the processor would find it."""
    (found,) = [a for a in adds.due_adds(conn) if a.id == add_id]
    return adds.settle(conn, client, found, report or Report())


def test_creator_name_drops_dates():
    assert adds.creator_name("よしなが, ふみ, 1971-") == "よしなが, ふみ"
    assert adds.creator_name("手塚, 治虫, 1928-1989") == "手塚, 治虫"
    assert adds.creator_name("詩原, ヒロ") == "詩原, ヒロ"


def test_adds_new_work(db):
    dsn, conn = db
    pid = publisher(dsn, "集英社")
    add_id = add(dsn, ONESHOT)
    report = Report()
    assert settle(conn, StubClient({ONESHOT: fixture("ndl-isbn-oneshot.xml")}), add_id, report) == "added"  # fmt: skip
    ((wid, title, reading, ap),) = q(
        dsn, 'SELECT id, title, "読み", "典拠形アクセス・ポイント" FROM "著作"'
    )
    # The creator's dates are dropped (ruling: 個人 優先名称 form).
    assert (title, reading, ap) == (
        "環と周",
        "タマキ ト アマネ",
        "よしなが, ふみ. 環と周",
    )
    assert q(
        dsn,
        'SELECT "典拠形アクセス・ポイント", language FROM "表現形" WHERE "著作_id" = %s',
        (wid,),
    ) == [("よしなが, ふみ. 環と周. 日本語", "ja")]
    ((tid, number, isbn, edition, pub, statement, released),) = q(
        dsn,
        'SELECT t.id, k."巻次", t.isbn, t."版表示", t."出版社_id", t."出版者", '
        't.release_date FROM "体現形" AS t JOIN "巻" AS k ON k.id = t."巻_id"',
    )
    # No readable volume on a new 著作: a one-shot, 巻次 1. issued "2023.10" is
    # partial, so no release date (F5).
    assert (number, isbn, edition, pub, statement, released) == (
        "1",
        ONESHOT,
        "通常版",
        pid,
        "集英社",
        None,
    )
    # seriesTitle is the label マーガレットコミックス: no シリーズ, so review.
    assert q(dsn, 'SELECT "体現形_id" FROM "体現形_シリーズ_未確認"') == [(tid,)]
    assert q(dsn, "SELECT status::text, isbn FROM purchase_list") == [("want", ONESHOT)]
    assert state(dsn, add_id)[0] == "added"
    assert [(i.kind, i.source_record) for i in report.items] == [
        (Kind.ADD_ADDED, str(add_id))
    ]


def test_adds_known_work(db):
    dsn, conn = db
    pid = publisher(dsn, "少年画報社")
    _, eid = work(dsn, "サチとユーカ", "詩原, ヒロ. サチとユーカ")
    # The 出版社 confirms (the record's label YKコミックス is no シリーズ).
    volume(dsn, eid, pid, "1", "9784785980009")
    add_id = add(dsn, WANTED)
    report = Report()
    assert settle(conn, StubClient({WANTED: fixture("ndl-isbn-wanted.xml")}), add_id, report) == "added"  # fmt: skip
    assert q(dsn, 'SELECT count(*) FROM "著作"') == [(1,)]
    assert q(
        dsn,
        'SELECT k."表現形_id", k."巻次" FROM "体現形" AS t '
        'JOIN "巻" AS k ON k.id = t."巻_id" WHERE t.isbn = %s',
        (WANTED,),
    ) == [(eid, "3")]
    # Confirmed by the 出版社 alone: a warning on the card and in the report.
    detail = "confirmed by the 出版社 少年画報社 alone (printed 少年画報社)"
    assert warnings(dsn, add_id) == [("publisher_only_match", detail)]
    assert [(i.kind, i.source_record, i.target, i.detail) for i in report.items] == [
        (Kind.ADD_ADDED, str(add_id), WANTED, "added"),
        (Kind.ADD_WARNING, str(add_id), WANTED, detail),
    ]


def test_adds_known_isbn_no_request(db):
    dsn, conn = db
    pid = publisher(dsn, "集英社")
    _, eid = work(dsn, "環と周", "環と周")
    tid = volume(dsn, eid, pid, "1", ONESHOT)
    q(
        dsn,
        'INSERT INTO "個別資料" ("体現形_id", status) VALUES (%s, \'shelved\')',
        (tid,),
    )
    client = StubClient({})
    assert settle(conn, client, add(dsn, ONESHOT)) == "already_tracked"
    assert client.calls == []


def test_adds_not_found(db):
    dsn, conn = db
    publisher(dsn, "集英社")
    before = counts(dsn)
    add_id = add(dsn, NOTFOUND)
    report = Report()
    client = StubClient({NOTFOUND: fixture("ndl-isbn-notfound.xml")})
    assert settle(conn, client, add_id, report) == "not_found"
    assert state(dsn, add_id)[:2] == ("kept", "not_found")
    assert counts(dsn) == before
    assert [i.kind for i in report.items] == [Kind.ADD_KEPT]


def test_adds_ambiguous(db):
    dsn, conn = db
    publisher(dsn, "集英社")
    work(dsn, "環と周", "環と周 (1)")
    work(dsn, "環と周", "環と周 (2)")
    before = counts(dsn)
    add_id = add(dsn, ONESHOT)
    (record,) = ndl.parse(fixture("ndl-isbn-oneshot.xml"))
    # The same title printed by a 出版者 no name matches (preflight F26).
    unknown = dataclasses.replace(record, isbns=frozenset({WANTED}), publisher="新星社")
    client = StubClient({ONESHOT: [record], WANTED: [unknown]})
    assert settle(conn, client, add_id) == "ambiguous"
    assert counts(dsn) == before
    other = add(dsn, WANTED)
    assert settle(conn, client, other) == "unknown_publisher"
    assert state(dsn, other) == ("kept", "unknown_publisher", "新星社")
    assert kept_variant(dsn, other)["suggested"] is None
    assert variant(dsn, "新星社") == (None, None)
    assert counts(dsn) == before


def test_adds_duplicate_records_merged(db):
    dsn, conn = db
    publisher(dsn, "集英社")
    (record,) = ndl.parse(fixture("ndl-isbn-oneshot.xml"))
    # NDL gives the volume in dcndl:volume, JPRO's record of the same book
    # only in the title (with full-width digit and space), and fewer fields.
    ndl_record = dataclasses.replace(record, volume="2")
    jpro = dataclasses.replace(
        record, title="環と周\u3000２", volume=None, creators=(), title_reading=None
    )
    add_id = add(dsn, ONESHOT)
    assert settle(conn, StubClient({ONESHOT: [jpro, ndl_record]}), add_id) == "added"
    # The new 著作's title has its volume number split off.
    assert q(
        dsn,
        'SELECT w.title, w."典拠形アクセス・ポイント", k."巻次" FROM "著作" AS w '
        'JOIN "表現形" AS e ON e."著作_id" = w.id JOIN "巻" AS k ON k."表現形_id" = e.id',
    ) == [("環と周", "よしなが, ふみ. 環と周", "2")]


@pytest.mark.parametrize(
    ("title", "volume", "outcome", "written"),
    [
        # dcndl:volume disagrees with the trailing number: the title is whole.
        ("NO.6", "1", "added", [("NO.6", "1")]),
        # a decimal volume, split at the space, never at the dot
        ("環と周 2.5", None, "added", [("環と周", "2.5")]),
        # a glued number and no dcndl:volume: title or volume?
        ("No.6", None, "ambiguous", []),
    ],
)
def test_adds_new_work_volume_split(db, title, volume, outcome, written):
    dsn, conn = db
    publisher(dsn, "集英社")
    (record,) = ndl.parse(fixture("ndl-isbn-oneshot.xml"))
    record = dataclasses.replace(record, title=title, volume=volume)
    add_id = add(dsn, ONESHOT)
    assert settle(conn, StubClient({ONESHOT: [record]}), add_id) == outcome
    assert (
        q(
            dsn,
            'SELECT w.title, k."巻次" FROM "著作" AS w JOIN "表現形" AS e '
            'ON e."著作_id" = w.id JOIN "巻" AS k ON k."表現形_id" = e.id',
        )
        == written
    )
    if not written:
        assert state(dsn, add_id) == ("kept", "ambiguous", "volume unclear")


def test_adds_volume_in_title(db):
    dsn, conn = db
    pid = publisher(dsn, "少年画報社")
    _, eid = work(dsn, "サチとユーカ", "サチとユーカ")
    volume(dsn, eid, pid, "1", "9784785980009")
    (record,) = ndl.parse(fixture("ndl-isbn-wanted.xml"))
    in_title = dataclasses.replace(record, title="サチとユーカ 3", volume=None)
    add_id = add(dsn, WANTED)
    assert settle(conn, StubClient({WANTED: [in_title]}), add_id) == "added"
    assert q(dsn, 'SELECT count(*) FROM "著作"') == [(1,)]
    assert q(dsn, 'SELECT "表現形_id", "巻次" FROM "巻" ORDER BY id') == [
        (eid, "1"),
        (eid, "3"),
    ]


def test_adds_spinoff_subtitle_kept(db):
    dsn, conn = db
    publisher(dsn, "少年画報社")
    work(dsn, "サチとユーカ", "サチとユーカ")
    (record,) = ndl.parse(fixture("ndl-isbn-wanted.xml"))
    spinoff = dataclasses.replace(record, title="サチとユーカ : 公式ファンブック")
    before = counts(dsn)
    add_id = add(dsn, WANTED)
    assert settle(conn, StubClient({WANTED: [spinoff]}), add_id) == "ambiguous"
    assert counts(dsn) == before


def test_adds_edition_marker_kept(db):
    dsn, conn = db
    publisher(dsn, "集英社")
    work(dsn, "環と周", "環と周")
    (record,) = ndl.parse(fixture("ndl-isbn-oneshot.xml"))
    marked = dataclasses.replace(record, title="環と周 新装版", volume="1")
    before = counts(dsn)
    add_id = add(dsn, ONESHOT)
    assert settle(conn, StubClient({ONESHOT: [marked]}), add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "edition 新装版")
    assert counts(dsn) == before


def test_adds_refused_write_kept_and_logged(db, monkeypatch, capsys):
    dsn, conn = db
    publisher(dsn, "集英社")
    real = adds.describe

    # A 版表示 the CHECK refuses, as a bug in describe would produce.
    def refused(conn, record, a):
        volume, found_variant, warning = real(conn, record, a)
        return volume | {"版表示": " "}, found_variant, warning

    monkeypatch.setattr(adds, "describe", refused)
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: fixture("ndl-isbn-oneshot.xml")})
    assert settle(conn, client, add_id) == "ambiguous"
    detail = "database refused (23514 体現形_版表示_check)"
    assert state(dsn, add_id) == ("kept", "ambiguous", detail)
    assert add_id not in [a.id for a in adds.due_adds(conn)]
    assert "23514 体現形_版表示_check" in capsys.readouterr().err
    assert counts(dsn)[0] == 0  # the 著作 insert was rolled back


def test_adds_known_work_no_volume_kept(db):
    dsn, conn = db
    pid = publisher(dsn, "集英社")
    _, eid = work(dsn, "環と周", "環と周")
    volume(dsn, eid, pid, "2", "9784088440002")
    before = counts(dsn)
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: fixture("ndl-isbn-oneshot.xml")})
    assert settle(conn, client, add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "no volume")
    assert counts(dsn) == before


KUSURIYA = "9784074108213"  # 薬屋のひとりごと 2, ヒーロー文庫, 主婦の友社


@pytest.mark.parametrize("case", ["other_publisher", "same_publisher_other_label", "unknown_publisher"])  # fmt: skip
def test_adds_title_match_unconfirmed(db, case):
    """#292: the manga 著作 of the same title is no match for the light novel,
    whether the 出版社 or the label disagrees, or nothing agrees (live reply,
    2026-12-08)."""
    dsn, conn = db
    square = publisher(dsn, "スクウェア・エニックス")
    shufu = None if case == "unknown_publisher" else publisher(dsn, "主婦の友社")
    _, eid = work(dsn, "薬屋のひとりごと", "薬屋のひとりごと")
    owner = shufu if case == "same_publisher_other_label" else square
    tid = volume(dsn, eid, owner, "1", "9784757550001")
    label(dsn, owner, "ビッグガンガンコミックス", tid)
    if case == "same_publisher_other_label":
        label(dsn, shufu, "ヒーロー文庫")
    before = counts(dsn)
    add_id = add(dsn, KUSURIYA)
    reply = fixture_ndl("kusuriya-lightnovel.xml")
    assert settle(conn, StubClient({KUSURIYA: reply}), add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "work unconfirmed")
    assert counts(dsn) == before
    if case == "unknown_publisher":
        # Review Focus 5: the variant is recorded, with no suggestion.
        assert variant(dsn, "主婦の友社") == (None, None)
        assert kept_variant(dsn, add_id)["name"] == "主婦の友社"
        assert q(dsn, 'SELECT count(*) FROM "出版社"') == [(1,)]


def test_adds_volume_without_isbn_takes_isbn(db):
    """The one ISBN-less 体現形 of the 巻 takes the ISBN, and the add its want
    copy (D8). The owned and bought cases differ only in SQL: 370's pgTAP."""
    dsn, conn = db
    pid = publisher(dsn, "少年画報社")
    _, eid = work(dsn, "サチとユーカ", "サチとユーカ")
    volume(dsn, eid, pid, "1", "9784785980009")
    tid = volume(dsn, eid, pid, "3")
    copy = q(
        dsn,
        'INSERT INTO "個別資料" ("体現形_id", status) VALUES (%s, \'want\') RETURNING id',
        (tid,),
    )[0][0]
    before = counts(dsn)
    add_id = add(dsn, WANTED)
    client = StubClient({WANTED: fixture("ndl-isbn-wanted.xml")})
    assert settle(conn, client, add_id) == "added"
    assert q(dsn, 'SELECT isbn FROM "体現形" WHERE id = %s', (tid,)) == [(WANTED,)]
    assert q(dsn, "SELECT identifier FROM seen_identifier") == [(WANTED,)]
    assert counts(dsn) == before
    assert q(
        dsn,
        'SELECT "個別資料_id" FROM shop_add_added WHERE shop_add_id = %s',
        (add_id,),
    ) == [(copy,)]


def test_adds_several_without_isbn_kept(db):
    dsn, conn = db
    pid = publisher(dsn, "少年画報社")
    _, eid = work(dsn, "サチとユーカ", "サチとユーカ")
    volume(dsn, eid, pid, "1", "9784785980009")
    volume(dsn, eid, pid, "3")
    # The natural key holds one ISBN-less 体現形 per 巻, 出版社 and 版表示.
    volume(dsn, eid, publisher(dsn, "白泉社"), "3")
    before = counts(dsn)
    add_id = add(dsn, WANTED)
    client = StubClient({WANTED: fixture("ndl-isbn-wanted.xml")})
    assert settle(conn, client, add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "volume exists without ISBN")
    assert counts(dsn) == before


def test_adds_unknown_publisher(db):
    """A new 著作 printed by a 出版者 no name matches: kept naming the
    variant, which suggests nothing; once linked, the add is queued and added
    under that 出版社 (preflight F14)."""
    dsn, conn = db
    publisher(dsn, "講談社")
    (record,) = ndl.parse(fixture("ndl-isbn-oneshot.xml"))
    record = dataclasses.replace(
        record, title="管狐のモナカ ２", volume=None, publisher="ＫＡＤＯＫＡＷＡ"
    )
    before = counts(dsn)
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: [record]})
    assert settle(conn, client, add_id) == "unknown_publisher"
    assert state(dsn, add_id) == ("kept", "unknown_publisher", "ＫＡＤＯＫＡＷＡ")
    named = kept_variant(dsn, add_id)
    assert (named["name"], named["suggested"]) == ("ＫＡＤＯＫＡＷＡ", None)
    assert variant(dsn, "ＫＡＤＯＫＡＷＡ") == (None, None)
    assert counts(dsn) == before
    assert q(dsn, 'SELECT count(*) FROM "出版社"') == [(1,)]
    kadokawa = publisher(dsn, "角川書店")
    q(dsn, "SELECT link_publisher_variant(%s, %s)", (named["id"], kadokawa))
    assert state(dsn, add_id)[0] == "queued"
    assert settle(conn, client, add_id) == "added"
    assert q(
        dsn,
        'SELECT w.title, k."巻次", t."出版社_id", t."出版者" FROM "体現形" AS t '
        'JOIN "巻" AS k ON k.id = t."巻_id" JOIN "表現形" AS e ON e.id = k."表現形_id" '
        'JOIN "著作" AS w ON w.id = e."著作_id"',
    ) == [("管狐のモナカ", "2", kadokawa, "ＫＡＤＯＫＡＷＡ")]


def test_adds_title_only_no_request(db):
    dsn, conn = db
    client = StubClient({})
    add_id = add(dsn, title="環と周")
    assert settle(conn, client, add_id) == "title_only"
    assert client.calls == []
    assert state(dsn, add_id)[:2] == ("kept", "title_only")


def test_adds_bought(db):
    dsn, conn = db
    publisher(dsn, "集英社")
    add_id = add(dsn, ONESHOT)
    store = q(
        dsn, "INSERT INTO \"小売店\" (english_name) VALUES ('試験書店') RETURNING id"
    )[0][0]
    bought = q(
        dsn,
        'INSERT INTO "購入" ("小売店_id", purchased_at, currency) '
        "VALUES (%s, now(), 'jpy') RETURNING id",
        (store,),
    )[0][0]
    # The line and its add in one statement: purchase_line_check runs at
    # commit, and a line alone is neither a copy nor an add.
    line = q(
        dsn,
        "WITH l AS (INSERT INTO purchase_line "
        '("購入_id", currency, line_number, price) '
        "VALUES (%s, 'jpy', 1, 500) RETURNING id) "
        "INSERT INTO shop_add_purchase (shop_add_id, purchase_line_id) "
        "SELECT %s, l.id FROM l RETURNING purchase_line_id",
        (bought, add_id),
    )[0][0]
    client = StubClient({ONESHOT: fixture("ndl-isbn-oneshot.xml")})
    assert settle(conn, client, add_id) == "added"
    assert q(
        dsn,
        'SELECT c.status::text, p.purchase_line_id, l."購入_id", l.price '
        'FROM "個別資料" AS c '
        'JOIN purchase_item AS p ON p."個別資料_id" = c.id '
        "JOIN purchase_line AS l ON l.id = p.purchase_line_id",
    ) == [("purchased", line, bought, 500)]


def test_adds_unreadable_reply_kept_not_found(db):
    dsn, conn = db
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: ndl.Unreadable("not OpenSearch")})
    assert settle(conn, client, add_id) == "not_found"
    assert state(dsn, add_id) == ("kept", "not_found", "unreadable reply")


def test_adds_no_reply_stays_queued(db):
    """No reply: the add stays queued, and later adds that need no request
    still settle (#237 comment, point 2)."""
    dsn, conn = db
    add_id = add(dsn, ONESHOT)
    titled = add(dsn, title="環と周")
    result = adds.process(conn, StubClient({ONESHOT: None}), Report())
    assert result == {"stopped": 1, "title_only": 1}
    assert state(dsn, add_id)[0] == "queued"
    assert state(dsn, titled)[:2] == ("kept", "title_only")


def test_adds_not_found_retried_after_a_week(db):
    dsn, conn = db
    six = add(dsn, NOTFOUND)
    q(
        dsn,
        "INSERT INTO shop_add_kept (shop_add_id, reason, modified_at) "
        "VALUES (%s, 'not_found', now() - interval '6 days')",
        (six,),
    )
    assert not adds.has_work(conn)
    eight = add(dsn, NOTFOUND)
    q(
        dsn,
        "INSERT INTO shop_add_kept (shop_add_id, reason, modified_at) "
        "VALUES (%s, 'not_found', now() - interval '8 days')",
        (eight,),
    )
    assert adds.has_work(conn)
    assert [a.id for a in adds.due_adds(conn)] == [eight]
    q(
        dsn,
        'INSERT INTO shop_add_found (shop_add_id, title, "出版者") '
        "VALUES (%s, '前回の記録', '集英社')",
        (eight,),
    )
    other = add(dsn, ONESHOT)
    q(
        dsn,
        "INSERT INTO shop_add_kept (shop_add_id, reason, modified_at) "
        "VALUES (%s, 'ambiguous', now() - interval '8 days')",
        (other,),
    )
    assert [a.id for a in adds.due_adds(conn)] == [eight]
    # Kept again without a record: the one it was kept with before goes.
    client = StubClient({NOTFOUND: fixture("ndl-isbn-notfound.xml")})
    assert settle(conn, client, eight) == "not_found"
    assert found(dsn, eight) is None


def kept_ago(dsn, add_id):
    q(
        dsn,
        "INSERT INTO shop_add_kept (shop_add_id, reason, modified_at) "
        "VALUES (%s, 'not_found', now() - interval '8 days')",
        (add_id,),
    )


def found(dsn, add_id):
    return q(dsn, "SELECT found FROM shop_add_state WHERE shop_add_id = %s", (add_id,))[0][0]  # fmt: skip


def test_adds_publishers_named(db):
    """Two 出版社 matched: the add is kept with the record it read (title
    with its volume, creators without dates, 出版者 as printed), which a
    retry, a 出版社 choice and the add's settling leave in place."""
    dsn, conn = db
    pid = publisher(dsn, "集英社")
    short = publisher(dsn, "集英")
    add_id = add(dsn, ONESHOT)
    (record,) = ndl.parse(fixture("ndl-isbn-oneshot.xml"))
    record = dataclasses.replace(record, volume="2", publisher="集英社 / 集英")
    client = StubClient({ONESHOT: [record]})
    assert settle(conn, client, add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "2 publishers")
    seen = {
        "title": "環と周 2",
        "creators": ["よしなが, ふみ"],
        "出版者": "集英社 / 集英",
    }
    assert found(dsn, add_id) == seen
    named = q(dsn, "SELECT publishers FROM shop_add_state WHERE shop_add_id = %s", (add_id,))[0][0]  # fmt: skip
    assert [p["出版社_id"] for p in named] == [short, pid]
    q(dsn, "SELECT retry_add(%s)", (op(dsn, add_id),))
    assert [a.id for a in adds.due_adds(conn)] == [add_id]
    assert settle(conn, client, add_id) == "ambiguous"
    assert client.calls == [ONESHOT, ONESHOT]
    q(dsn, "SELECT choose_add_publisher(%s, %s)", (op(dsn, add_id), pid))
    (due,) = adds.due_adds(conn)
    assert (due.id, due.publisher_id) == (add_id, pid)
    assert adds.settle(conn, client, due, Report()) == "added"
    (got,) = q(dsn, 'SELECT "出版社_id" FROM "体現形" WHERE isbn = %s', (ONESHOT,))[0]
    assert got == pid
    assert found(dsn, add_id) == seen


def test_adds_withdrawn_not_looked_up(db):
    dsn, conn = db
    client = StubClient({NOTFOUND: fixture("ndl-isbn-notfound.xml")})
    a = add(dsn, NOTFOUND)
    kept_ago(dsn, a)
    q(dsn, "SELECT withdraw_add(%s)", (op(dsn, a),))
    assert not adds.has_work(conn)
    assert adds.process(conn, client, Report()) == {}
    assert client.calls == []
    b = add(dsn, NOTFOUND)
    kept_ago(dsn, b)
    (found,) = adds.due_adds(conn)
    q(dsn, "SELECT withdraw_add(%s)", (op(dsn, b),))
    report = Report()
    assert adds.settle(conn, client, found, report) == "withdrawn"
    assert state(dsn, b)[0] == "withdrawn"
    assert q(dsn, "SELECT count(*) FROM shop_add_kept WHERE shop_add_id = %s", (b,))[0][0] == 0  # fmt: skip
    (item,) = report.items
    assert (item.kind, item.detail) == (Kind.ADD_KEPT, "withdrawn")


def test_adds_lock_wait_leaves_ndl_adds_queued(db, worker, monkeypatch):
    """A turn that does not come within LOCK_TIMEOUT (cut to 1 s): the add
    that needs NDL stays queued, a title-only add still settles, and one
    ndl-lock-held line says so; nothing is requested (#237, design D6)."""
    dsn, conn = db
    oneshot = add(dsn, ONESHOT)
    add(dsn, title="環と周")
    assert adds.LOCK_TIMEOUT == 300
    monkeypatch.setattr(adds, "LOCK_TIMEOUT", 1)
    sent: list = []
    session = SimpleNamespace(get=lambda *a, **k: sent.append(a))
    client = ndl.Client(
        session, budget=adds.BUDGET, max_retry_after=adds.LOCK_TIMEOUT,
        sleep=lambda s: None,
    )  # fmt: skip
    report = Report()
    with locks.connect(worker) as holder, locks.connect(worker) as lock_conn:
        assert locks.lock(holder, locks.NDL)
        run = locks.NdlRun(lock_conn, "adds", {})
        client.gate = locks.Gate(lock_conn, run, wait=adds.LOCK_TIMEOUT)
        result = adds.process(conn, client, report)
    assert result == {"stopped": 1, "title_only": 1}
    assert sent == []
    assert state(dsn, oneshot)[0] == "queued"
    assert [i.kind for i in report.items] == [Kind.NDL_LOCK_HELD, Kind.ADD_KEPT]
    assert report.items[0].detail == (
        "waited 1 s for a turn at the NDL lock; adds that need NDL stay queued"
    )


def oneshot(**fields):
    """The 環と周 record (集英社, label マーガレットコミックス), with fields
    replaced."""
    (record,) = ndl.parse(fixture("ndl-isbn-oneshot.xml"))
    return dataclasses.replace(record, **fields)


def released(dsn, isbn):
    """(著作 id, edition_type, 巻次, 出版社, 出版者) of the ISBN's 体現形."""
    return q(
        dsn,
        'SELECT e."著作_id", k.edition_type::text, k."巻次", t."出版社_id", '
        't."出版者" FROM "体現形" AS t JOIN "巻" AS k ON k.id = t."巻_id" '
        'JOIN "表現形" AS e ON e.id = k."表現形_id" WHERE t.isbn = %s',
        (isbn,),
    )


@pytest.mark.parametrize("printed", ["ＫＡＤＯＫＡＷＡ", "ＫＡＤＯＫＡＷＡ / 角川書店"])
def test_adds_linked_variant_matches(db, printed):
    """A linked variant matches its 出版社; two names of one 出版社 are one."""
    dsn, conn = db
    kadokawa = publisher(dsn, "角川書店")
    link(dsn, "ＫＡＤＯＫＡＷＡ", kadokawa)
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: [oneshot(publisher=printed)]})
    assert settle(conn, client, add_id) == "added"
    ((_, _, _, pid, statement),) = released(dsn, ONESHOT)
    assert (pid, statement) == (kadokawa, printed)


def test_adds_unknown_publisher_known_work(db):
    """An unknown 出版者 on a 著作 its label confirms: filed under the 著作's
    latest 出版社, which the variant suggests; no warning (D4 step 5, D16)."""
    dsn, conn = db
    kadokawa = publisher(dsn, "角川書店")
    wid, eid = work(dsn, "サチとユーカ", "サチとユーカ")
    tid = volume(dsn, eid, kadokawa, "1", "9784785980009")
    kadocomi = label(dsn, kadokawa, "カドコミ", tid)
    (record,) = ndl.parse(fixture("ndl-isbn-wanted.xml"))
    record = dataclasses.replace(
        record, publisher="ＫＡＤＯＫＡＷＡ", series_title="カドコミ"
    )
    # The label alone, or with the 出版社 (Task 4's review: both bases).
    assert adds._confirmed(conn, wid, record, frozenset()) == "label"
    assert adds._confirmed(conn, wid, record, frozenset({kadokawa})) == "both"
    conn.rollback()
    add_id = add(dsn, WANTED)
    report = Report()
    assert settle(conn, StubClient({WANTED: [record]}), add_id, report) == "added"
    assert released(dsn, WANTED) == [(wid, "単行本", "3", kadokawa, "ＫＡＤＯＫＡＷＡ")]
    assert q(
        dsn,
        'SELECT s."シリーズ_id" FROM "体現形_シリーズ" AS s '
        'JOIN "体現形" AS t ON t.id = s."体現形_id" WHERE t.isbn = %s',
        (WANTED,),
    ) == [(kadocomi,)]
    assert q(dsn, 'SELECT count(*) FROM "出版社"') == [(1,)]
    assert variant(dsn, "ＫＡＤＯＫＡＷＡ") == (None, kadokawa)
    assert warnings(dsn, add_id) == []
    assert [i.kind for i in report.items] == [Kind.ADD_ADDED]


def test_adds_variant_and_other_house_ambiguous(db):
    """Review Focus 3: a linked variant and another house's native name are
    two 出版社, never one filed silently."""
    dsn, conn = db
    kadokawa = publisher(dsn, "角川書店")
    kodansha = publisher(dsn, "講談社")
    link(dsn, "ＫＡＤＯＫＡＷＡ", kadokawa)
    before = counts(dsn)
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: [oneshot(publisher="ＫＡＤＯＫＡＷＡ / 講談社")]})
    assert settle(conn, client, add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "2 publishers")
    named = q(dsn, "SELECT publishers FROM shop_add_state WHERE shop_add_id = %s", (add_id,))[0][0]  # fmt: skip
    assert sorted(p["出版社_id"] for p in named) == sorted([kadokawa, kodansha])
    assert counts(dsn) == before


def test_adds_separate_work(db):
    dsn, conn = db
    publisher(dsn, "集英社")
    first, _ = work(dsn, "環と周", "環と周 (1)")
    second, _ = work(dsn, "環と周", "環と周 (2)")
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: fixture("ndl-isbn-oneshot.xml")})
    assert settle(conn, client, add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "several works")
    q(dsn, "SELECT choose_add_separate_work(%s)", (op(dsn, add_id),))
    assert settle(conn, client, add_id) == "added"
    ((wid, _, number, _, _),) = released(dsn, ONESHOT)
    assert wid not in (first, second)
    assert number == "1"
    assert q(dsn, 'SELECT title FROM "著作" WHERE id = %s', (wid,)) == [("環と周",)]


def test_adds_separate_work_spinoff_title(db):
    dsn, conn = db
    publisher(dsn, "集英社")
    base, _ = work(dsn, "試験", "試験")
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: [oneshot(title="試験 : 外伝")]})
    assert settle(conn, client, add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "spin-off: 外伝")
    q(dsn, "SELECT choose_add_separate_work(%s)", (op(dsn, add_id),))
    assert settle(conn, client, add_id) == "added"
    ((wid, _, _, _, _),) = released(dsn, ONESHOT)
    assert q(dsn, 'SELECT title FROM "著作" WHERE id = %s', (wid,)) == [
        ("試験 : 外伝",)
    ]
    # A spin-off printed as a 新装版: kept for the marker, then for the
    # subtitle; the separate work files its volume in the 新装版 run (review-5
    # I1), where a run choice and a separate work would otherwise undo each
    # other.
    marked = add(dsn, WANTED)
    record = oneshot(title="試験 新装版 : 外伝", isbns=frozenset({WANTED}))
    client = StubClient({WANTED: [record]})
    assert settle(conn, client, marked) == "ambiguous"
    assert state(dsn, marked) == ("kept", "ambiguous", "edition 新装版")
    q(dsn, "SELECT file_add_under_run(%s, %s, '新装版')", (op(dsn, marked), base))
    assert settle(conn, client, marked) == "ambiguous"
    assert state(dsn, marked) == ("kept", "ambiguous", "spin-off: 外伝")
    q(dsn, "SELECT choose_add_separate_work(%s)", (op(dsn, marked),))
    assert settle(conn, client, marked) == "added"
    ((spinoff, edition, number, _, _),) = released(dsn, WANTED)
    assert spinoff not in (base, wid)
    assert (edition, number) == ("新装版", "1")
    assert q(dsn, 'SELECT title FROM "著作" WHERE id = %s', (spinoff,)) == [
        ("試験 : 外伝",)
    ]


def test_adds_run_existing(db):
    """Filed under the 新装版 run the owner chose. The 著作's volumes are of
    another 出版社, so only the owner's choice files it: _confirmed is not
    asked (D16, "when the owner chose no 著作")."""
    dsn, conn = db
    shueisha = publisher(dsn, "集英社")
    kodansha = publisher(dsn, "講談社")
    wid, eid = work(dsn, "試験", "試験")
    volume(dsn, eid, kodansha, "1", "9784063000016")
    volume(dsn, eid, kodansha, "1", "9784063000023", "新装版")
    volume(dsn, eid, kodansha, "2", "9784063000030", "新装版")
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: [oneshot(title="試験 新装版 3", volume=None)]})
    assert settle(conn, client, add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "edition 新装版")
    q(dsn, "SELECT file_add_under_run(%s, %s, '新装版')", (op(dsn, add_id), wid))
    assert settle(conn, client, add_id) == "added"
    assert released(dsn, ONESHOT) == [(wid, "新装版", "3", shueisha, "集英社")]
    assert runs(dsn, eid) == {"単行本": ["1"], "新装版": ["1", "2", "3"]}


def test_adds_run_new(db):
    dsn, conn = db
    shueisha = publisher(dsn, "集英社")
    wid, eid = work(dsn, "試験", "試験")
    volume(dsn, eid, shueisha, "1", "9784088000015")
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: [oneshot(title="試験 文庫版 1", volume=None)]})
    assert settle(conn, client, add_id) == "ambiguous"
    q(dsn, "SELECT file_add_under_run(%s, %s, '文庫版')", (op(dsn, add_id), wid))
    assert settle(conn, client, add_id) == "added"
    assert released(dsn, ONESHOT) == [(wid, "文庫版", "1", shueisha, "集英社")]
    assert runs(dsn, eid) == {"単行本": ["1"], "文庫版": ["1"]}


def test_adds_run_typed_volume(db):
    """A record with no volume, filed under a run: kept again for the 巻次
    (preflight F25, so the card offers the run again), then added with the
    typed one."""
    dsn, conn = db
    shueisha = publisher(dsn, "集英社")
    wid, eid = work(dsn, "試験", "試験")
    volume(dsn, eid, shueisha, "1", "9784088000015")
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: [oneshot(title="試験 愛蔵版", volume=None)]})
    assert settle(conn, client, add_id) == "ambiguous"
    q(dsn, "SELECT file_add_under_run(%s, %s, '愛蔵版')", (op(dsn, add_id), wid))
    before = counts(dsn)
    assert settle(conn, client, add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "edition 愛蔵版")
    assert counts(dsn) == before
    q(dsn, "SELECT file_add_under_run(%s, %s, '愛蔵版', '2')", (op(dsn, add_id), wid))
    assert settle(conn, client, add_id) == "added"
    assert released(dsn, ONESHOT) == [(wid, "愛蔵版", "2", shueisha, "集英社")]


def choose_new(dsn, add_id, title, number):
    """The owner's new-著作 choice (kept-add-new-work D3)."""
    q(
        dsn,
        "SELECT choose_add_new_work(%s, %s, %s)",
        (op(dsn, add_id), title, number),
    )


def new_work(dsn, isbn):
    """(title, 読み, access point, the ja 表現形's access point) of the 著作
    holding the ISBN."""
    return q(
        dsn,
        'SELECT w.title, w."読み", w."典拠形アクセス・ポイント", '
        'e."典拠形アクセス・ポイント" FROM "体現形" AS t '
        'JOIN "巻" AS k ON k.id = t."巻_id" '
        'JOIN "表現形" AS e ON e.id = k."表現形_id" '
        'JOIN "著作" AS w ON w.id = e."著作_id" WHERE t.isbn = %s',
        (isbn,),
    )[0]


def test_adds_new_work_chosen_glued_volume(db):
    """A glued volume number (「管狐のモナカ２」, no dcndl:volume) is kept
    volume unclear; the owner's new 著作 is made on the next pass, under the
    出版社 a linked variant names, with the record's reading fitted to the
    owner's title, and the receipt line gets its copy (kept-add-new-work D4;
    spec catalog/volume-drafts, "A glued volume number made into a new
    著作")."""
    dsn, conn = db
    kadokawa = publisher(dsn, "角川書店")
    link(dsn, "ＫＡＤＯＫＡＷＡ", kadokawa)
    add_id = add(dsn, ONESHOT)
    store = q(
        dsn, "INSERT INTO \"小売店\" (english_name) VALUES ('試験書店') RETURNING id"
    )[0][0]
    bought = q(
        dsn,
        'INSERT INTO "購入" ("小売店_id", purchased_at, currency) '
        "VALUES (%s, now(), 'jpy') RETURNING id",
        (store,),
    )[0][0]
    line = q(
        dsn,
        "WITH l AS (INSERT INTO purchase_line "
        '("購入_id", currency, line_number, price) '
        "VALUES (%s, 'jpy', 1, 700) RETURNING id) "
        "INSERT INTO shop_add_purchase (shop_add_id, purchase_line_id) "
        "SELECT %s, l.id FROM l RETURNING purchase_line_id",
        (bought, add_id),
    )[0][0]
    record = oneshot(
        title="管狐のモナカ２",
        volume=None,
        publisher="ＫＡＤＯＫＡＷＡ",
        title_reading="クダギツネ ノ モナカ ２",
    )
    client = StubClient({ONESHOT: [record]})
    assert settle(conn, client, add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "volume unclear")
    choose_new(dsn, add_id, "管狐のモナカ", "2")
    assert settle(conn, client, add_id) == "added"
    assert new_work(dsn, ONESHOT) == (
        "管狐のモナカ",
        "クダギツネ ノ モナカ",
        "よしなが, ふみ. 管狐のモナカ",
        "よしなが, ふみ. 管狐のモナカ. 日本語",
    )
    ((_, edition, number, pid, statement),) = released(dsn, ONESHOT)
    assert (edition, number, pid, statement) == (
        "単行本",
        "2",
        kadokawa,
        "ＫＡＤＯＫＡＷＡ",
    )
    assert q(
        dsn,
        'SELECT c.status::text FROM "個別資料" AS c '
        'JOIN purchase_item AS p ON p."個別資料_id" = c.id '
        "WHERE p.purchase_line_id = %s",
        (line,),
    ) == [("purchased",)]
    assert state(dsn, add_id)[0] == "added"


def test_adds_new_work_access_point_qualified(db):
    """The owner's title collides with an existing access point: qualified
    " (2)", as any new 著作 is; 「第02巻」 is reduced to 2; and a reading of a
    record whose title is not the owner's is left out (D4; spec "Access points
    as the processor forms them", "The owner's 巻次 is reduced to its
    number")."""
    dsn, conn = db
    publisher(dsn, "集英社")
    work(dsn, "試験", "よしなが, ふみ. 試験")
    add_id = add(dsn, ONESHOT)
    record = oneshot(title="別題３", volume=None, title_reading="ベツダイ")
    client = StubClient({ONESHOT: [record]})
    assert settle(conn, client, add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "volume unclear")
    choose_new(dsn, add_id, "試験", "第02巻")
    assert settle(conn, client, add_id) == "added"
    assert new_work(dsn, ONESHOT) == (
        "試験",
        None,
        "よしなが, ふみ. 試験 (2)",
        "よしなが, ふみ. 試験 (2). 日本語",
    )
    assert released(dsn, ONESHOT)[0][2] == "2"


def test_adds_new_work_reading_keeps_its_number_with_the_title(db):
    """The owner keeps the number in the title (「管狐のモナカ２」, volume 1):
    the reading's number stays too, so it is not katakana and is left out
    rather than stored cut (review M2; kept-add-new-work D4)."""
    dsn, conn = db
    link(dsn, "ＫＡＤＯＫＡＷＡ", publisher(dsn, "角川書店"))
    add_id = add(dsn, ONESHOT)
    record = oneshot(
        title="管狐のモナカ２",
        volume=None,
        publisher="ＫＡＤＯＫＡＷＡ",
        title_reading="クダギツネ ノ モナカ ２",
    )
    client = StubClient({ONESHOT: [record]})
    assert settle(conn, client, add_id) == "ambiguous"
    choose_new(dsn, add_id, "管狐のモナカ２", "1")
    assert settle(conn, client, add_id) == "added"
    assert new_work(dsn, ONESHOT)[:2] == ("管狐のモナカ２", None)


def test_adds_new_work_unknown_publisher_waits(db):
    """An unknown 出版者: kept naming the variant, the choice kept; once the
    variant is linked, added under the owner's title and 巻次 (spec "An unknown
    出版者 waits for its link")."""
    dsn, conn = db
    shinsei = publisher(dsn, "新星社")
    add_id = add(dsn, ONESHOT)
    record = oneshot(title="新星作品２", volume=None, publisher="新星出版")
    client = StubClient({ONESHOT: [record]})
    # An unknown 出版者 is kept before the volume is read: the keep comes
    # from the worker's function directly.
    q(
        dsn,
        "SELECT keep_add(%s, 'ambiguous', 'volume unclear', NULL, NULL, NULL)",
        (add_id,),
    )
    choose_new(dsn, add_id, "新星作品", "2")
    before = counts(dsn)
    assert settle(conn, client, add_id) == "unknown_publisher"
    assert state(dsn, add_id) == ("kept", "unknown_publisher", "新星出版")
    assert counts(dsn) == before
    choice = q(dsn, "SELECT work_choice FROM shop_add_state WHERE shop_add_id = %s", (add_id,))[0][0]  # fmt: skip
    assert choice == {"kind": "new", "title": "新星作品", "巻次": "2"}
    link(dsn, "新星出版", shinsei)
    assert settle(conn, client, add_id) == "added"
    assert new_work(dsn, ONESHOT)[0] == "新星作品"
    ((_, _, number, pid, _),) = released(dsn, ONESHOT)
    assert (number, pid) == ("2", shinsei)


AWAITING = "9784253000000"


def awaiting(dsn, number="2", name="秋田書店", isbn=AWAITING):
    """A 体現形 made from the book, awaiting NDL: (体現形 id, 出版社 id)."""
    pid = publisher(dsn, name)
    _, eid = work(dsn, f"環と周 {isbn}", f"環と周 {isbn}")
    tid = volume(dsn, eid, pid, number, isbn=isbn)
    q(dsn, 'INSERT INTO release_awaiting_ndl ("体現形_id") VALUES (%s)', (tid,))
    return tid, pid


def record(**fields):
    return oneshot(**({"isbns": frozenset({AWAITING}), "volume": "2"} | fields))


def made(dsn, tid):
    """(release_date, 出版者, 巻次, 出版社 id, marks left, ISBN seen)."""
    return q(
        dsn,
        'SELECT t.release_date::text, t."出版者", k."巻次", t."出版社_id", '
        '(SELECT count(*) FROM release_awaiting_ndl WHERE "体現形_id" = t.id), '
        "(SELECT count(*) FROM seen_identifier WHERE source_kind = 'ndl_search' "
        'AND identifier = t.isbn) FROM "体現形" AS t JOIN "巻" AS k ON k.id = t."巻_id" '
        "WHERE t.id = %s",
        (tid,),
    )[0]


def test_release_confirmed(db):
    dsn, conn = db
    tid, pid = awaiting(dsn)
    client = StubClient({AWAITING: [record(issued="2027-01-09", publisher="秋田書店")]})
    rep = Report()
    assert adds.confirm_releases(conn, client, rep) == {"confirmed": 1}
    assert made(dsn, tid) == ("2027-01-09", "秋田書店", "2", pid, 0, 1)
    assert [(i.kind, i.target) for i in rep.items] == [
        (Kind.RELEASE_CONFIRMED, AWAITING)
    ]


def test_release_still_missing_waits(db):
    dsn, conn = db
    tid, _ = awaiting(dsn)
    client = StubClient({AWAITING: []})
    rep = Report()
    assert adds.confirm_releases(conn, client, rep) == {"waiting": 1}
    assert made(dsn, tid)[4] == 1 and made(dsn, tid)[:2] == (None, None)
    (later,) = q(
        dsn,
        "SELECT next_lookup_at > now() + interval '6 days' FROM release_awaiting_ndl",
    )[0]
    assert later and not rep.items
    # Not due for a week: a second pass sends nothing.
    adds.confirm_releases(conn, client, rep)
    assert client.calls == [AWAITING]
    assert not adds.has_work(conn)


def test_release_differs_reported(db):
    dsn, conn = db
    tid, pid = awaiting(dsn)
    publisher(dsn, "講談社")
    client = StubClient({AWAITING: [record(publisher="講談社", volume="3")]})
    rep = Report()
    assert adds.confirm_releases(conn, client, rep) == {"confirmed": 1}
    assert made(dsn, tid) == (None, "講談社", "2", pid, 0, 1)
    kinds = {i.kind: i for i in rep.items}
    assert set(kinds) == {Kind.RELEASE_CONFIRMED, Kind.RELEASE_DIFFERS}
    detail = kinds[Kind.RELEASE_DIFFERS].detail
    assert "2 → 3" in detail and "秋田書店" in detail and "講談社" in detail


def test_release_offline_sends_nothing(db):
    dsn, conn = db
    awaiting(dsn)
    client = StubClient({})
    assert adds.confirm_releases(conn, client, Report(), offline=True) == {}
    assert client.calls == []


def test_has_work_counts_due_marks(db):
    dsn, conn = db
    assert not adds.has_work(conn)
    awaiting(dsn)
    assert adds.has_work(conn)


def test_release_number_compared_bare(db):
    """A stored 「02」 and a record reading 2 are the same 巻次: no differs."""
    dsn, conn = db
    tid, _ = awaiting(dsn, number="02")
    client = StubClient({AWAITING: [record(publisher="秋田書店")]})
    rep = Report()
    adds.confirm_releases(conn, client, rep)
    assert [i.kind for i in rep.items] == [Kind.RELEASE_CONFIRMED]


def test_release_refused_waits_a_week(db, monkeypatch):
    """A confirm_release the database refuses leaves no due mark behind."""
    dsn, conn = db
    tid, _ = awaiting(dsn)
    monkeypatch.setattr(adds, "_release_date", lambda issued: "not a date")
    client = StubClient({AWAITING: [record(issued="2027-01-09")]})
    rep = Report()
    assert adds.confirm_releases(conn, client, rep) == {"failed": 1}
    assert [i.kind for i in rep.items] == [Kind.RELEASE_FAILED]
    assert made(dsn, tid)[4] == 1
    assert not adds.has_work(conn)


def test_release_stop_ends_the_pass(db):
    """No reply stops the pass: the next mark is not looked up, both stay due;
    a lock wait that expired is reported."""
    dsn, conn = db
    awaiting(dsn)
    awaiting(dsn, isbn="9784253000017", name="小学館")
    client = StubClient({AWAITING: None, "9784253000017": []})
    client.stopped = locks.LockWaitExpired(300.0)
    rep = Report()
    assert adds.confirm_releases(conn, client, rep) == {"stopped": 1}
    assert len(client.calls) == 1
    assert [i.kind for i in rep.items] == [Kind.NDL_LOCK_HELD]
    assert adds.has_work(conn)

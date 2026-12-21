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


def volume(dsn, eid, pid, number, isbn=None):
    """A 単行本 巻 with one 通常版 体現形; returns the 体現形 id."""
    q(
        dsn,
        "INSERT INTO edition_run (\"表現形_id\", edition_type) VALUES (%s, '単行本') "
        "ON CONFLICT DO NOTHING",
        (eid,),
    )
    kid = q(
        dsn,
        'INSERT INTO "巻" ("表現形_id", edition_type, "巻次") '
        "VALUES (%s, '単行本', %s) RETURNING id",
        (eid, number),
    )[0][0]
    return q(
        dsn,
        'INSERT INTO "体現形" ("巻_id", "キャリア種別", isbn, "版表示", "出版社_id") '
        "VALUES (%s, '冊子', %s, '通常版', %s) RETURNING id",
        (kid, isbn, pid),
    )[0][0]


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
    assert settle(conn, StubClient({WANTED: fixture("ndl-isbn-wanted.xml")}), add_id) == "added"  # fmt: skip
    assert q(dsn, 'SELECT count(*) FROM "著作"') == [(1,)]
    assert q(
        dsn,
        'SELECT k."表現形_id", k."巻次" FROM "体現形" AS t '
        'JOIN "巻" AS k ON k.id = t."巻_id" WHERE t.isbn = %s',
        (WANTED,),
    ) == [(eid, "3")]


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
    client = StubClient({ONESHOT: fixture("ndl-isbn-oneshot.xml")})
    assert settle(conn, client, add_id) == "ambiguous"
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
    monkeypatch.setattr(
        adds, "describe", lambda c, r, p=None: real(c, r, p) | {"版表示": " "}
    )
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


@pytest.mark.parametrize("other_label", [False, True], ids=["other_publisher", "same_publisher_other_label"])  # fmt: skip
def test_adds_title_match_unconfirmed(db, other_label):
    """#292: the manga 著作 of the same title is no match for the light novel,
    whether the 出版社 or the label disagrees (live reply, 2026-12-08)."""
    dsn, conn = db
    square = publisher(dsn, "スクウェア・エニックス")
    shufu = publisher(dsn, "主婦の友社")
    _, eid = work(dsn, "薬屋のひとりごと", "薬屋のひとりごと")
    owner = shufu if other_label else square
    tid = volume(dsn, eid, owner, "1", "9784757550001")
    label(dsn, owner, "ビッグガンガンコミックス", tid)
    if other_label:
        label(dsn, shufu, "ヒーロー文庫")
    before = counts(dsn)
    add_id = add(dsn, KUSURIYA)
    reply = fixture_ndl("kusuriya-lightnovel.xml")
    assert settle(conn, StubClient({KUSURIYA: reply}), add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "work unconfirmed")
    assert counts(dsn) == before


def test_adds_volume_without_isbn_kept(db):
    dsn, conn = db
    pid = publisher(dsn, "少年画報社")
    _, eid = work(dsn, "サチとユーカ", "サチとユーカ")
    volume(dsn, eid, pid, "3")
    before = counts(dsn)
    add_id = add(dsn, WANTED)
    client = StubClient({WANTED: fixture("ndl-isbn-wanted.xml")})
    assert settle(conn, client, add_id) == "ambiguous"
    assert state(dsn, add_id) == ("kept", "ambiguous", "volume exists without ISBN")
    assert counts(dsn) == before


def test_adds_unknown_publisher(db):
    dsn, conn = db
    publisher(dsn, "講談社")
    add_id = add(dsn, ONESHOT)
    client = StubClient({ONESHOT: fixture("ndl-isbn-oneshot.xml")})
    assert settle(conn, client, add_id) == "unknown_publisher"
    assert state(dsn, add_id) == ("kept", "unknown_publisher", "集英社")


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

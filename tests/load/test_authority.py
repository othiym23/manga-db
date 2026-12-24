"""NDL SRU parsing, the 典拠ID decision, and load:authority (Docker).

The fixture is a live reply, see authority.py. Nothing here calls NDL."""

import datetime as dt
import re

import psycopg
import pytest

import authority
import isbn as isbn_mod
import ndl
import people
from authority import Agent
from tests.load.conftest import REPO, rec
from report import FAILING, Kind, Report
from tests.load.test_load_volumes import (
    HERO,
    JP_LABEL,
    JP_PUB,
    US_LABEL,
    US_PUB,
    execute,
    kinds,
    manga,
    rows,
    work,
)
from tests.load.test_load_volumes import run as load

FIXTURE = REPO / "tests" / "load" / "fixtures" / "sru_isbn_9784591151662.xml"


def reply() -> bytes:
    return FIXTURE.read_bytes()


def test_sru_endpoint():
    assert authority.SRU == "https://ndlsearch.ndl.go.jp/api/sru"


def test_parse_fixture_gives_both_creators():
    assert authority.parse(reply()) == [
        [
            Agent("00190555", "深沢, 美潮", "フカザワ, ミシオ"),
            Agent("00960195", "山田, J太", "ヤマダ, Jタ"),
        ]
    ]


def test_agent_without_about_is_dropped():
    xml = reply().replace(
        b'<foaf:Agent rdf:about="http://id.ndl.go.jp/auth/entity/00960195">',
        b"<foaf:Agent>",
    )
    assert authority.parse(xml) == [
        [Agent("00190555", "深沢, 美潮", "フカザワ, ミシオ")]
    ]


def test_agent_with_other_uri_is_dropped():
    xml = reply().replace(
        b"http://id.ndl.go.jp/auth/entity/00960195", b"http://example.org/x/1"
    )
    assert [a.id for a in authority.parse(xml)[0]] == ["00190555"]


def test_agent_without_reading_has_none():
    xml = (
        reply()
        .decode()
        .replace("<dcndl:transcription>ヤマダ, Jタ</dcndl:transcription>", "")
        .encode()
    )
    assert authority.parse(xml)[0][1] == Agent("00960195", "山田, J太", None)


def test_no_records_gives_empty_list():
    xml = (
        b'<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">'
        b"<numberOfRecords>0</numberOfRecords></searchRetrieveResponse>"
    )
    assert authority.parse(xml) == []


def test_strip_date():
    assert authority.strip_date("吉田, 桃子, 1982-") == ("吉田, 桃子", "1982-")
    assert authority.strip_date("吉田, 桃子, 1982-2020") == ("吉田, 桃子", "1982-2020")
    assert authority.strip_date("山田, J太") == ("山田, J太", None)
    # Issue #169: other date forms
    for date in ("-1920", "1982.5-", "1982.5.3-2020.1.2", "1850?-1920?"):
        assert authority.strip_date(f"吉田, 桃子, {date}") == ("吉田, 桃子", date)
    # not a date qualifier: left in the name
    for name in ("吉田, 1982", "吉田, 桃子, 19820", "吉田, 桃子, ca. 1850-", "X, 12-"):
        assert authority.strip_date(name) == (name, None)


# --- decide (pure) -----------------------------------------------------------

YAMADA_NDL = Agent("00960195", "山田, J太", "ヤマダ, Jタ")


def test_decide_sure_match():
    books = [authority.parse(reply())]
    assert authority.decide("山田, J太", books, set(), "ヤマダ, Jタ") == (
        "00960195",
        [],
    )


def test_decide_conflicting_ids():
    other = Agent("00000002", "山田, J太", "ヤマダ, Jタ")
    found, lines = authority.decide("山田, J太", [[[YAMADA_NDL]], [[other]]], set())
    assert found is None
    text = " ".join(lines)
    assert "00960195" in text and "00000002" in text


def test_decide_pairs_each_id_with_its_isbn():
    # Issue #165: a review line says which book each 典拠ID came from.
    other = Agent("00000002", "山田, J太", "ヤマダ, Jタ")
    found, lines = authority.decide(
        "山田, J太",
        [[[YAMADA_NDL]], [[other]], [[YAMADA_NDL]]],
        set(),
        isbns=["9784000000001", "9784000000002", "9784000000003"],
    )
    assert found is None
    (line,) = lines
    assert "00960195" in line and "00000002" in line
    assert "ISBN 9784000000001, 9784000000003" in line
    assert "ISBN 9784000000002" in line


def test_decide_reading_difference():
    found, lines = authority.decide(
        "山田, J太", [[[YAMADA_NDL]]], set(), "ヤマダ, ジェイタ"
    )
    assert found == "00960195"
    text = " ".join(lines)
    assert "ヤマダ, Jタ" in text and "ヤマダ, ジェイタ" in text


def test_decide_date_qualifier():
    agent = Agent("00000001", "吉田, 桃子, 1982-", "ヨシダ, モモコ, 1982-")
    assert authority.decide("吉田, 桃子", [[[agent]]], set(), "ヨシダ, モモコ") == (
        "00000001",
        [],
    )


def test_decide_date_is_shown_beside_a_real_difference():
    agent = Agent("00000001", "吉田, 桃子, 1982-", "ヨシダ, モモコ, 1982-")
    found, lines = authority.decide("吉田, 桃子", [[[agent]]], set(), "ヨシダ, モモ")
    assert found == "00000001"
    assert "1982-" in " ".join(lines)


def test_decide_id_in_use():
    found, lines = authority.decide("山田, J太", [[[YAMADA_NDL]]], {"00960195"})
    assert found is None
    assert "00960195" in " ".join(lines)


def test_decide_namesakes_on_one_record():
    twin = Agent("00000002", "山田, J太", None)
    found, lines = authority.decide("山田, J太", [[[YAMADA_NDL, twin]]], set())
    assert found is None
    assert "00000002" in " ".join(lines)


def test_decide_no_matching_creator():
    found, lines = authority.decide("鈴木, 一郎", [authority.parse(reply())], set())
    assert found is None
    assert lines


def test_decide_no_record():
    found, lines = authority.decide("鈴木, 一郎", [[], [[]]], set())
    assert found is None
    assert lines


def test_decide_missing_transcription_is_no_reading_difference():
    agent = Agent("001261422", "FLOWERCHILD", None)
    assert authority.decide(
        "FLOWERCHILD", [[[agent]]], set(), "フラワーチャイルド"
    ) == (
        "001261422",
        [],
    )


def test_decide_comma_form_difference_matches_and_is_listed():
    found, lines = authority.decide("山田J太", [[[YAMADA_NDL]]], set(), "ヤマダ, Jタ")
    assert found == "00960195"
    text = " ".join(lines)
    assert "山田, J太" in text and "山田J太" in text


def test_decide_match_folds_width_and_case():
    agent = Agent("00000003", "ＫＡＴＯ, Ｊ太", None)
    assert authority.decide("kato, j太", [[[agent]]], set())[0] == "00000003"


def test_decide_ignores_other_creators():
    fukazawa = Agent("00190555", "深沢, 美潮", "フカザワ, ミシオ")
    found, _ = authority.decide("山田, J太", [[[fukazawa, YAMADA_NDL]]], set())
    assert found == "00960195"


def test_decide_malformed_id_goes_to_review():
    agent = Agent("1234567", "山田, J太", None)  # the column takes 8 or 9 digits
    found, lines = authority.decide("山田, J太", [[[agent]]], set())
    assert found is None
    assert "1234567" in " ".join(lines)


# --- run (Docker) ------------------------------------------------------------

FIXTURE_ISBN = "9784591151662"


def isbn13(n: int) -> str:
    body = f"978409{n:06d}"
    return body + isbn_mod._check13(body)


def sru(*records) -> bytes:
    """An SRU reply in the fixture's shape: one record per argument, each a
    list of (id or None, name, reading or None)."""

    def agent(id_, name, reading):
        about = f' rdf:about="http://id.ndl.go.jp/auth/entity/{id_}"' if id_ else ""
        yomi = (
            f"<dcndl:transcription>{reading}</dcndl:transcription>" if reading else ""
        )
        return (
            f"<dcterms:creator><foaf:Agent{about}><foaf:name>{name}</foaf:name>"
            f"{yomi}</foaf:Agent></dcterms:creator>"
        )

    body = "".join(
        "<record><recordData>"
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcndl="http://ndl.go.jp/dcndl/terms/" '
        'xmlns:foaf="http://xmlns.com/foaf/0.1/"><dcndl:BibResource>'
        + "".join(agent(*a) for a in r)
        + "</dcndl:BibResource></rdf:RDF></recordData></record>"
        for r in records
    )
    return (
        '<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">'
        f"<numberOfRecords>{len(records)}</numberOfRecords>"
        f"<records>{body}</records></searchRetrieveResponse>"
    ).encode()


EMPTY = sru()


class Reply:
    def __init__(self, status, content=b""):
        self.status_code = status
        self.content = content
        self.headers = {}


class SruSession:
    """Answers by the query's ISBN: bytes for a 200 reply, an int for a status."""

    def __init__(self, replies=None, default=EMPTY):
        self.replies = replies or {}
        self.default = default
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, dict(params)))
        found = re.search(r"isbn=(\d{13})", params["query"])
        answer = self.replies.get(found.group(1) if found else None, self.default)
        return Reply(answer) if isinstance(answer, int) else Reply(200, answer)

    def isbns(self):
        return [re.search(r"isbn=(\d{13})", p["query"]).group(1) for _, p in self.calls]


def client(session, **kw):
    return ndl.Client(session, sleep=lambda s: None, clock=lambda: 0.0, **kw)


def person(suffix, name, yomi, romaji):
    return rec(suffix, **{"名前": name, "ヨミ": yomi, "romaji name": romaji})


P_YAMADA = person("A1", "山田, J太", "ヤマダ, Jタ", "Yamada, J-ta")
P_FUKAZAWA = person("A2", "深沢, 美潮", "フカザワ, ミシオ", "Fukazawa, Mishio")
P_YOSHIDA = person("A3", "吉田, 桃子", "ヨシダ, モモコ", "Yoshida, Momoko")
P_NOISBN = person("A4", "無, 名前", "ナシ, ナマエ", "Nashi, Namae")


def volume(suffix, w, number, creators, isbn=None):
    extra = {"publisher page": f"https://example.jp/{isbn}"} if isbn else {}
    return manga(
        suffix,
        w,
        number,
        f"{w['fields']['原題']}{number}",
        **{"著者": [p["id"] for p in creators]} | extra,
    )


def base(people_records, work_records, manga_records):
    return {
        "出版社": [JP_PUB, US_PUB],
        "stores": [],
        "レーベル": [JP_LABEL, US_LABEL, HERO],
        "著者": list(people_records),
        "作品": list(work_records),
        "紙単行本": list(manga_records),
        "書籍": [],
    }


def lookup(dsn, ndl_client, limit=None, all_people=False, run_id=None):
    report = Report()
    with psycopg.connect(dsn) as conn:
        authority.run(
            conn, ndl_client, report, limit, all_people=all_people, run_id=run_id
        )
    return report


def recorded_run(dsn):
    """An ndl_run for load:authority with its authority_run row; its id."""
    with psycopg.connect(dsn) as conn:
        (run_id,) = conn.execute(
            "INSERT INTO ndl_run (client, started_at, options) "
            "VALUES ('load:authority', now(), '{}') RETURNING id"
        ).fetchone()
        conn.commit()
        authority.start_run(conn, run_id)
        conn.commit()
    return run_id


def summary(dsn, run_id):
    with psycopg.connect(dsn) as conn:
        return authority.summary(conn, run_id)


def attempt(dsn, name, outcome, days_ago, isbns):
    """An earlier lookup of the 個人 named name, days_ago days back."""
    execute(
        dsn,
        "INSERT INTO authority_lookup_attempt (個人_id, attempted_at, outcome, isbns) "
        "SELECT id, now() - make_interval(days => %s), %s, %s "
        'FROM "個人" WHERE "優先名称" = %s',
        (days_ago, outcome, isbns, name),
    )


def attempts(dsn):
    return {
        name: (outcome, sorted(isbns))
        for name, outcome, isbns in rows(
            dsn,
            'SELECT p."優先名称", a.outcome, a.isbns FROM authority_lookup_attempt a '
            'JOIN "個人" p ON p.id = a.個人_id',
        )
    }


def ids(dsn):
    return dict(rows(dsn, 'SELECT "優先名称", "典拠ID" FROM "個人" ORDER BY id'))


def review(report):
    return kinds(report, Kind.AUTHORITY_REVIEW)


def progress(dsn):
    """authority_person_progress by name: (isbns, answered)."""
    return {
        name: (isbns, answered)
        for name, isbns, answered in rows(
            dsn,
            'SELECT p."優先名称", v.isbns, v.answered '
            'FROM authority_person_progress v JOIN "個人" p ON p.id = v.個人_id',
        )
    }


def one_book(people_records, isbn=FIXTURE_ISBN):
    w = work("W1", "A")
    return base(people_records, [w], [volume("V1", w, 1, people_records, isbn)])


@pytest.mark.docker
def test_sure_match_sets_id(migrated_db):
    load(migrated_db, one_book([P_YAMADA]))
    session = SruSession({FIXTURE_ISBN: reply()})
    report = lookup(migrated_db, client(session))
    assert ids(migrated_db) == {"山田, J太": "00960195"}
    assert review(report) == []


@pytest.mark.docker
def test_other_providers_ignored(migrated_db):
    load(migrated_db, one_book([P_YAMADA]))
    # The only record names the creator without an NDL authority URI.
    session = SruSession({FIXTURE_ISBN: sru([(None, "山田, J太", "ヤマダ, Jタ")])})
    report = lookup(migrated_db, client(session))
    assert ids(migrated_db) == {"山田, J太": None}
    assert len(review(report)) == 1
    ((url, params),) = session.calls
    assert url == authority.SRU
    assert params == {
        "operation": "searchRetrieve",
        "version": "1.2",
        "recordSchema": "dcndl",
        "recordPacking": "xml",
        "query": f"isbn={FIXTURE_ISBN} AND dpid=iss-ndl-opac",
    }


@pytest.mark.docker
def test_conflicting_ids_review(migrated_db):
    # 深沢 (first in id order) fetches book 2; 山田's own first book names him
    # 00960195, and the reply already fetched for book 2 names him 00000002.
    a, b = work("W1", "A"), work("W2", "B")
    first, second = isbn13(1), isbn13(2)
    fukazawa = person("A0", "深沢, 美潮", "フカザワ, ミシオ", "Fukazawa, Mishio")
    load(
        migrated_db,
        base(
            [fukazawa, P_YAMADA],
            [a, b],
            [
                volume("V1", a, 1, [P_YAMADA], first),
                volume("V2", b, 1, [P_YAMADA, fukazawa], second),
            ],
        ),
    )
    execute(
        migrated_db,
        'UPDATE "体現形" SET publication_date = %s WHERE isbn = %s',
        (dt.date(2001, 1, 1), first),
    )
    session = SruSession(
        {
            first: sru([("00960195", "山田, J太", "ヤマダ, Jタ")]),
            second: sru(
                [
                    ("00190555", "深沢, 美潮", "フカザワ, ミシオ"),
                    ("00000002", "山田, J太", "ヤマダ, Jタ"),
                ]
            ),
        }
    )
    report = lookup(migrated_db, client(session))
    assert ids(migrated_db) == {"深沢, 美潮": "00190555", "山田, J太": None}
    (item,) = review(report)
    assert "00960195" in item.detail and "00000002" in item.detail
    assert session.isbns() == [second, first]  # book 2 was not fetched twice


@pytest.mark.docker
def test_reading_difference_reported(migrated_db):
    jeita = person("A1", "山田, J太", "ヤマダ, ジェイタ", "Yamada, J-ta")
    load(migrated_db, one_book([jeita]))
    report = lookup(migrated_db, client(SruSession({FIXTURE_ISBN: reply()})))
    assert ids(migrated_db) == {"山田, J太": "00960195"}
    assert rows(migrated_db, 'SELECT "優先名称の読み"::text FROM "個人"') == [
        ("ヤマダ, ジェイタ",)
    ]
    (item,) = review(report)
    assert "ヤマダ, Jタ" in item.detail and "ヤマダ, ジェイタ" in item.detail
    assert item.source_table == "著者" and item.source_record == jeita["id"]


@pytest.mark.docker
def test_ndl_down_stops_early(migrated_db, capsys):
    a, b = work("W1", "A"), work("W2", "B")
    load(
        migrated_db,
        base(
            [P_YAMADA, P_FUKAZAWA],
            [a, b],
            [
                volume("V1", a, 1, [P_YAMADA], isbn13(1)),
                volume("V2", b, 1, [P_FUKAZAWA], isbn13(2)),
            ],
        ),
    )
    session = SruSession(default=503)
    run_id = recorded_run(migrated_db)
    report = lookup(
        migrated_db, client(session, backoff=(), give_up_after=1), run_id=run_id
    )
    assert ids(migrated_db) == {"山田, J太": None, "深沢, 美潮": None}
    assert len(session.calls) == 1  # gave up: no further requests
    # The 個人 the client gave up on is listed and counted as failed (F10).
    assert [(i.source_record, i.detail) for i in review(report)] == [
        (
            P_YAMADA["id"],
            "NDL lookup failed with 0 of 1 ISBNs answered; left for the next run",
        )
    ]
    err = capsys.readouterr().err
    assert "not answering" in err
    assert "lookups failed for 1 people" in err
    done = summary(migrated_db, run_id)
    assert ", 1 failed; " in done and done.endswith("; 1 review lines")


@pytest.mark.docker
def test_interrupt_writes_the_report(migrated_db, monkeypatch, tmp_path, capsys):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "load_cli_interrupt", REPO / "scripts" / "load" / "__main__.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    # 山田 has no book, so goes to review without a request; 吉田's one ISBN
    # is answered and his ID set; 深沢's lookup is interrupted at his third
    # ISBN (Ctrl-C, or SIGTERM, which takes the same path).
    w1, w2 = work("W1", "A"), work("W2", "B")
    # 吉田 before 深沢 in id order.
    yoshida = person("A2", "吉田, 桃子", "ヨシダ, モモコ", "Yoshida, Momoko")
    fukazawa = person("A3", "深沢, 美潮", "フカザワ, ミシオ", "Fukazawa, Mishio")
    yoshida_isbn = isbn13(9)
    numbers = [isbn13(n) for n in range(1, 6)]  # 深沢's, in this order
    load(
        migrated_db,
        base(
            [P_YAMADA, yoshida, fukazawa],
            [w1, w2],
            [volume("V9", w2, 1, [yoshida], yoshida_isbn)]
            + [volume(f"V{n}", w1, n, [fukazawa], numbers[n - 1]) for n in range(1, 6)],
        ),
    )
    for n, number in enumerate(numbers, start=1):
        execute(
            migrated_db,
            'UPDATE "体現形" SET publication_date = %s WHERE isbn = %s',
            (dt.date(2001, 1, n), number),
        )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOAD_DSN", migrated_db)

    # 深沢's third request is refused (429), and Ctrl-C comes while the run
    # sleeps NDL's shared wait, holding the NDL lock. The fake sleep, as the
    # client's own, is the one the gate sleeps the wait through (F2).
    real = ndl.Client

    def interrupted_sleep(seconds):
        if seconds > 30:  # the shared wait, not the 30 s spacing
            raise KeyboardInterrupt

    def scripted(session, **kw):
        refused = SruSession(
            {
                yoshida_isbn: sru([("00000003", "吉田, 桃子", "ヨシダ, モモコ")]),
                numbers[2]: 429,
            }
        )
        return real(refused, sleep=interrupted_sleep, clock=lambda: 0.0, **kw)

    monkeypatch.setattr(cli.ndl, "Client", scripted)
    assert cli.main(["authority"]) == 130
    captured = capsys.readouterr()
    assert "interrupted; the remaining people are left for the next run" in captured.err
    assert (
        "authority: 2 people looked up: 1 set (0 with differences), 0 for review, "
        "1 without an ISBN, 0 failed;" in captured.out
    )
    (csv,) = (tmp_path / "data" / "review").glob("load-*.csv")
    assert "rec000000000000A1" in csv.read_text(encoding="utf-8")  # 山田 only
    assert attempts(migrated_db) == {  # 深沢 untouched
        "山田, J太": ("no-isbn", []),
        "吉田, 桃子": ("set", [yoshida_isbn]),
    }
    import locks

    [(run_id,)] = rows(
        migrated_db,
        "SELECT r.id FROM ndl_run r JOIN ndl_run_end e ON e.run_id = r.id "
        "WHERE r.client = 'load:authority' AND e.how = 'interrupted'",
    )
    assert rows(
        migrated_db,
        "SELECT ended_by, requests FROM ndl_turn WHERE run_id = %s ORDER BY taken_at",
        (run_id,),
    ) == [("quota", 3), ("429", 1), ("interrupted", 0)]
    assert rows(
        migrated_db, "SELECT replies FROM ndl_run_status WHERE id = %s", (run_id,)
    ) == [(3,)]
    assert rows(
        migrated_db,
        "SELECT people_looked_up FROM authority_run WHERE run_id = %s",
        (run_id,),
    ) == [(2,)]
    with psycopg.connect(migrated_db, autocommit=True) as other:  # both free
        assert locks.try_lock(other, locks.NDL)
        assert locks.try_lock(other, locks.run_key(run_id))
    # The replies read before the interrupt are kept: the next run asks only
    # for 深沢's other three ISBNs (spec "An interrupted run keeps its replies").
    assert progress(migrated_db)["深沢, 美潮"] == (5, 2)
    session = SruSession()
    lookup(migrated_db, real(session, sleep=lambda s: None, clock=lambda: 0.0))
    assert session.isbns() == numbers[2:]


@pytest.mark.docker
def test_ndl_down_exits_zero(migrated_db, monkeypatch, tmp_path, capsys):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "load_cli_authority", REPO / "scripts" / "load" / "__main__.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    load(migrated_db, one_book([P_YAMADA]))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOAD_DSN", migrated_db)
    monkeypatch.setattr(ndl.Client, "get", lambda self, endpoint, params: None)
    assert cli.main(["authority", "--limit", "5"]) == 0
    # One person: the run ends before the client gives up, still with a message.
    assert "NDL Search" in capsys.readouterr().err
    assert list((tmp_path / "data" / "review").glob("load-*.csv"))
    assert ids(migrated_db) == {"山田, J太": None}


@pytest.mark.docker
def test_unreadable_reply_is_a_failed_lookup(migrated_db):
    a, b = work("W1", "A"), work("W2", "B")
    load(
        migrated_db,
        base(
            [P_YAMADA, P_FUKAZAWA],
            [a, b],
            [
                volume("V1", a, 1, [P_YAMADA], isbn13(1)),
                volume("V2", b, 1, [P_FUKAZAWA], isbn13(2)),
            ],
        ),
    )
    session = SruSession(
        {
            isbn13(1): b"<not xml",
            isbn13(2): sru([("00190555", "深沢, 美潮", "フカザワ, ミシオ")]),
        }
    )
    report = lookup(migrated_db, client(session))
    assert ids(migrated_db) == {"山田, J太": None, "深沢, 美潮": "00190555"}
    (item,) = review(report)
    assert "failed" in item.detail
    assert isbn13(1) in item.candidates
    # Never a reply it could not read (spec: the reply store).
    assert rows(
        migrated_db,
        "SELECT count(*) FROM authority_reply WHERE isbn = %s",
        (isbn13(1),),
    ) == [(0,)]


@pytest.mark.docker
def test_unreadable_replies_count_toward_give_up(migrated_db, capsys):
    a, b = work("W1", "A"), work("W2", "B")
    load(
        migrated_db,
        base(
            [P_YAMADA, P_FUKAZAWA],
            [a, b],
            [
                volume("V1", a, 1, [P_YAMADA], isbn13(1)),
                volume("V2", b, 1, [P_FUKAZAWA], isbn13(2)),
            ],
        ),
    )
    session = SruSession(default=b"<not xml")
    client_ = client(session, give_up_after=1)
    lookup(migrated_db, client_)
    assert client_.gave_up
    assert len(session.calls) == 1  # gave up: no further requests
    assert "not answering" in capsys.readouterr().err


@pytest.mark.docker
def test_date_qualifier_matches(migrated_db):
    load(migrated_db, one_book([P_YOSHIDA]))
    session = SruSession(
        {FIXTURE_ISBN: sru([("00000001", "吉田, 桃子, 1982-", "ヨシダ, モモコ")])}
    )
    report = lookup(migrated_db, client(session))
    assert ids(migrated_db) == {"吉田, 桃子": "00000001"}
    assert review(report) == []


@pytest.mark.docker
def test_id_held_by_another_person_goes_to_review(migrated_db):
    load(migrated_db, one_book([P_YAMADA, P_FUKAZAWA]))
    execute(
        migrated_db,
        'UPDATE "個人" SET "典拠ID" = %s WHERE "優先名称" = %s',
        ("00960195", "深沢, 美潮"),
    )
    report = lookup(migrated_db, client(SruSession({FIXTURE_ISBN: reply()})))
    assert ids(migrated_db) == {"山田, J太": None, "深沢, 美潮": "00960195"}
    (item,) = review(report)
    assert "00960195" in item.detail


@pytest.mark.docker
def test_id_taken_meanwhile_goes_to_review(migrated_db, monkeypatch, capsys):
    w = work("W1", "A")
    load(
        migrated_db,
        base(
            [P_YAMADA, P_FUKAZAWA],
            [w],
            [volume("V1", w, 1, [P_YAMADA], FIXTURE_ISBN)],
        ),
    )
    real = authority.decide
    taken = []

    def decide_after_another_writer(*args, **kwargs):
        if not taken:  # only the first call: a retry must see the ID in use
            taken.append(True)
            with psycopg.connect(migrated_db) as other:
                other.execute(
                    'UPDATE "個人" SET "典拠ID" = %s WHERE "優先名称" = %s',
                    ("00960195", "深沢, 美潮"),
                )
        return real(*args, **kwargs)

    monkeypatch.setattr(authority, "decide", decide_after_another_writer)
    session = SruSession({FIXTURE_ISBN: reply()})
    report = lookup(migrated_db, client(session))
    assert ids(migrated_db) == {"山田, J太": None, "深沢, 美潮": "00960195"}
    # B has no book, so it also gets its own no-ISBN line: only A's names the ID
    (item,) = [i for i in review(report) if "00960195" in i.detail]
    assert "00960195 is already on another 個人" in item.detail
    assert attempts(migrated_db)["山田, J太"] == ("review", [FIXTURE_ISBN])
    # Under SERIALIZABLE the clash is a 40001: the whole decision is retried
    assert "serialization failure, retry 1" in capsys.readouterr().err
    session.calls.clear()
    lookup(migrated_db, client(session))
    assert session.isbns() == []


@pytest.mark.docker
def test_unique_violation_on_set_goes_to_review(migrated_db, monkeypatch, capsys):
    """The 23505 path: decide is given a stale view (the ID looks free) while
    the row that holds it is visible, so the UPDATE fails on the unique index."""
    w = work("W1", "A")
    load(
        migrated_db,
        base(
            [P_YAMADA, P_FUKAZAWA],
            [w],
            [volume("V1", w, 1, [P_YAMADA], FIXTURE_ISBN)],
        ),
    )
    execute(
        migrated_db,
        'UPDATE "個人" SET "典拠ID" = %s WHERE "優先名称" = %s',
        ("00960195", "深沢, 美潮"),
    )
    real = authority.decide
    calls = []

    def stale_first(name, books, in_use, reading=None, isbns=None):
        calls.append(set(in_use))
        return real(name, books, set() if len(calls) == 1 else in_use, reading, isbns)

    monkeypatch.setattr(authority, "decide", stale_first)
    report = lookup(migrated_db, client(SruSession({FIXTURE_ISBN: reply()})))
    assert calls == [{"00960195"}, {"00960195"}]
    assert "serialization failure" not in capsys.readouterr().err
    assert ids(migrated_db) == {"山田, J太": None, "深沢, 美潮": "00960195"}
    (item,) = [i for i in review(report) if "00960195" in i.detail]
    assert "00960195 is already on another 個人" in item.detail
    assert attempts(migrated_db)["山田, J太"] == ("review", [FIXTURE_ISBN])


@pytest.mark.docker
def test_namesakes_on_one_record_go_to_review(migrated_db):
    load(migrated_db, one_book([P_YAMADA]))
    session = SruSession(
        {
            FIXTURE_ISBN: sru(
                [
                    ("00960195", "山田, J太", "ヤマダ, Jタ"),
                    ("00000002", "山田, J太", "ヤマダ, Jタ"),
                ]
            )
        }
    )
    report = lookup(migrated_db, client(session))
    assert ids(migrated_db) == {"山田, J太": None}
    (item,) = review(report)
    assert "00960195" in item.detail and "00000002" in item.detail


@pytest.mark.docker
def test_contents_credit_supplies_isbn(migrated_db):
    # 深沢's own volume has no ISBN; a story of hers sits in the contents of
    # 山田's volume, which does.
    a, b = work("W1", "A"), work("W2", "B")
    load(
        migrated_db,
        base(
            [P_YAMADA, P_FUKAZAWA],
            [a, b],
            [
                volume("V1", a, 1, [P_YAMADA], FIXTURE_ISBN),
                volume("V2", b, 1, [P_FUKAZAWA]),
            ],
        ),
    )
    execute(
        migrated_db,
        'INSERT INTO "内容細目" ("巻_id", position, "著作_id") '
        'SELECT t."巻_id", 1, w.id FROM "体現形" t, "著作" w '
        "WHERE t.isbn = %s AND w.title = 'B'",
        (FIXTURE_ISBN,),
    )
    execute(
        migrated_db,
        'UPDATE "個人" SET "典拠ID" = %s WHERE "優先名称" = %s',
        ("00960195", "山田, J太"),
    )
    report = lookup(migrated_db, client(SruSession({FIXTURE_ISBN: reply()})))
    assert ids(migrated_db) == {"山田, J太": "00960195", "深沢, 美潮": "00190555"}
    assert review(report) == []


@pytest.mark.docker
def test_no_isbn_is_listed(migrated_db):
    load(migrated_db, one_book([P_YAMADA], isbn=None))
    session = SruSession()
    report = lookup(migrated_db, client(session))
    assert session.calls == []
    (item,) = review(report)
    assert "no ISBN" in item.detail
    assert item.source_record == P_YAMADA["id"]


@pytest.mark.docker
def test_existing_id_is_never_replaced(migrated_db):
    load(migrated_db, one_book([P_YAMADA]))
    execute(migrated_db, 'UPDATE "個人" SET "典拠ID" = %s', ("00000009",))
    session = SruSession({FIXTURE_ISBN: reply()})
    report = lookup(migrated_db, client(session))
    assert ids(migrated_db) == {"山田, J太": "00000009"}
    assert session.calls == []
    assert report.items == []


@pytest.mark.docker
def test_every_isbn_is_looked_up(migrated_db):
    w = work("W1", "A")
    load(
        migrated_db,
        base(
            [P_YAMADA],
            [w],
            [volume(f"V{n}", w, n, [P_YAMADA], isbn13(n)) for n in range(1, 6)],
        ),
    )
    session = SruSession()  # nothing catalogued
    report = lookup(migrated_db, client(session))
    assert sorted(session.isbns()) == [isbn13(n) for n in range(1, 6)]
    (item,) = review(report)
    assert item.detail == "no NDL record for the ISBNs looked up"
    assert item.candidates.count("ISBN") == 5


@pytest.mark.docker
def test_one_request_per_isbn_per_run(migrated_db):
    load(migrated_db, one_book([P_YAMADA, P_FUKAZAWA]))
    session = SruSession({FIXTURE_ISBN: reply()})
    lookup(migrated_db, client(session))
    assert session.isbns() == [FIXTURE_ISBN]
    assert ids(migrated_db) == {"山田, J太": "00960195", "深沢, 美潮": "00190555"}


@pytest.mark.docker
def test_oldest_publication_first_nulls_last(migrated_db):
    w = work("W1", "A")
    load(
        migrated_db,
        base(
            [P_YAMADA],
            [w],
            [volume(f"V{n}", w, n, [P_YAMADA], isbn13(n)) for n in range(1, 4)],
        ),
    )
    execute(
        migrated_db,
        'UPDATE "体現形" SET publication_date = %s WHERE isbn = %s',
        (dt.date(2020, 1, 1), isbn13(3)),
    )
    execute(
        migrated_db,
        'UPDATE "体現形" SET publication_date = %s WHERE isbn = %s',
        (dt.date(2021, 1, 1), isbn13(2)),
    )
    session = SruSession()
    lookup(migrated_db, client(session))
    assert session.isbns() == [isbn13(3), isbn13(2), isbn13(1)]


@pytest.mark.docker
def test_conflict_in_a_later_book_goes_to_review(migrated_db):
    w = work("W1", "A")
    load(
        migrated_db,
        base(
            [P_YAMADA],
            [w],
            [volume(f"V{n}", w, n, [P_YAMADA], isbn13(n)) for n in range(1, 4)],
        ),
    )
    for n in (1, 2, 3):
        execute(
            migrated_db,
            'UPDATE "体現形" SET publication_date = %s WHERE isbn = %s',
            (dt.date(2000 + n, 1, 1), isbn13(n)),
        )
    match = sru([("00960195", "山田, J太", "ヤマダ, Jタ")])
    session = SruSession(
        {
            isbn13(1): match,
            isbn13(2): match,
            isbn13(3): sru([("00000003", "山田, J太", "ヤマダ, Jタ")]),
        }
    )
    report = lookup(migrated_db, client(session))
    assert session.isbns() == [isbn13(1), isbn13(2), isbn13(3)]
    assert ids(migrated_db) == {"山田, J太": None}
    (item,) = review(report)
    assert "00960195" in item.detail and "00000003" in item.detail


@pytest.mark.docker
def test_limit_counts_people(migrated_db):
    load(migrated_db, one_book([P_YAMADA, P_FUKAZAWA], isbn=None))
    report = lookup(migrated_db, client(SruSession()), limit=1)
    assert [i.source_record for i in review(report)] == [P_YAMADA["id"]]


# --- remembering and skipping ------------------------------------------------


@pytest.mark.docker
def test_recent_review_is_skipped(migrated_db):
    load(migrated_db, one_book([P_YAMADA]))
    attempt(migrated_db, "山田, J太", "review", 10, [FIXTURE_ISBN])
    session = SruSession({FIXTURE_ISBN: reply()})
    report = lookup(migrated_db, client(session))
    assert session.isbns() == []
    assert report.items == []
    assert ids(migrated_db) == {"山田, J太": None}


@pytest.mark.docker
def test_failed_lookup_is_retried(migrated_db):
    load(migrated_db, one_book([P_YAMADA]))
    attempt(migrated_db, "山田, J太", "failed", 1, [FIXTURE_ISBN])
    session = SruSession({FIXTURE_ISBN: reply()})
    lookup(migrated_db, client(session))
    assert session.isbns() == [FIXTURE_ISBN]
    assert ids(migrated_db) == {"山田, J太": "00960195"}


@pytest.mark.docker
def test_new_book_brings_person_back(migrated_db):
    w = work("W1", "A")
    load(
        migrated_db,
        base(
            [P_YAMADA],
            [w],
            [volume(f"V{n}", w, n, [P_YAMADA], isbn13(n)) for n in (1, 2)],
        ),
    )
    attempt(migrated_db, "山田, J太", "review", 10, [isbn13(1)])
    session = SruSession()
    lookup(migrated_db, client(session))
    assert sorted(session.isbns()) == [isbn13(1), isbn13(2)]


@pytest.mark.docker
def test_removed_isbn_keeps_the_skip(migrated_db):
    load(migrated_db, one_book([P_YAMADA]))
    attempt(migrated_db, "山田, J太", "review", 10, [FIXTURE_ISBN, isbn13(9)])
    session = SruSession({FIXTURE_ISBN: reply()})
    lookup(migrated_db, client(session))
    assert session.isbns() == []


@pytest.mark.docker
def test_old_attempt_is_looked_up_again(migrated_db):
    load(migrated_db, one_book([P_YAMADA]))
    attempt(migrated_db, "山田, J太", "review", 31, [FIXTURE_ISBN])
    session = SruSession({FIXTURE_ISBN: reply()})
    lookup(migrated_db, client(session))
    assert session.isbns() == [FIXTURE_ISBN]
    assert attempts(migrated_db) == {"山田, J太": ("set", [FIXTURE_ISBN])}


@pytest.mark.docker
def test_all_ignores_history(migrated_db):
    load(migrated_db, one_book([P_YAMADA]))
    attempt(migrated_db, "山田, J太", "review", 10, [FIXTURE_ISBN])
    session = SruSession({FIXTURE_ISBN: reply()})
    lookup(migrated_db, client(session), all_people=True)
    assert session.isbns() == [FIXTURE_ISBN]
    assert attempts(migrated_db) == {"山田, J太": ("set", [FIXTURE_ISBN])}


# --- kept replies (#237) -----------------------------------------------------


@pytest.mark.docker
def test_failed_lookup_resumes_from_kept_replies(migrated_db, monkeypatch, tmp_path):
    """#237: replies read before a failure are kept, so the next run requests
    only the rest, and decides as if all had come in one run; people who share
    a book share its request, in the same run and a later one; a 個人 whose
    ISBNs all have kept replies takes no turn at the NDL lock (spec
    ingestion/airtable-loaders, "A failed lookup resumes where it stopped",
    "A failed lookup reports its progress", "Kept replies give the same
    decision", "People who share a book share its request", "A kept reply
    takes no turn")."""
    import locks
    from tests.load.test_locks import holder_pid

    w1, w2 = work("W1", "A"), work("W2", "B")
    i1, i2, i3, i4 = (isbn13(n) for n in range(1, 5))
    load(
        migrated_db,
        base(
            [P_YAMADA, P_YOSHIDA],
            [w1, w2],
            [volume("V1", w1, 1, [P_YAMADA, P_YOSHIDA], i1)]
            + [volume(f"V{n}", w2, n, [P_YAMADA], isbn13(n)) for n in (2, 3, 4)],
        ),
    )
    for n in (1, 2, 3, 4):
        execute(
            migrated_db,
            'UPDATE "体現形" SET publication_date = %s WHERE isbn = %s',
            (dt.date(2000 + n, 1, 1), isbn13(n)),
        )
    same = sru([("00960195", "山田, J太", "ヤマダ, Jタ")])
    other = sru([("00000002", "山田, J太", "ヤマダ, Jタ")])
    replies = {i1: same, i2: same, i3: same, i4: other}

    # Run 1: i3 fails. i1's record does not name 吉田: review.
    session = SruSession({i1: same, i2: same, i3: 503})
    report = lookup(migrated_db, client(session, backoff=(), give_up_after=5))
    assert session.isbns() == [i1, i2, i3]  # 吉田 shares i1's request
    by_name = {i.source_record: i.detail for i in review(report)}
    assert by_name[P_YAMADA["id"]] == (
        "NDL lookup failed with 2 of 4 ISBNs answered; left for the next run"
    )
    assert by_name[P_YOSHIDA["id"]] == "no creator named 吉田, 桃子 in 1 NDL record(s)"
    assert progress(migrated_db)["山田, J太"] == (4, 2)

    # Run 2: only i3 and i4 are requested (吉田 is skipped as recent).
    session = SruSession(replies)
    report = lookup(migrated_db, client(session))
    assert session.isbns() == [i3, i4]
    assert ids(migrated_db)["山田, J太"] is None
    books = [authority.parse(replies[n]) for n in (i1, i2, i3, i4)]
    _, lines = authority.decide(
        "山田, J太", books, set(), "ヤマダ, Jタ", [i1, i2, i3, i4]
    )
    (item,) = review(report)
    assert item.detail == "; ".join(lines)
    assert f"00960195 山田, J太 (ヤマダ, Jタ) [ISBN {i1}, {i2}, {i3}]" in item.detail
    assert f"00000002 山田, J太 (ヤマダ, Jタ) [ISBN {i4}]" in item.detail

    # Run 3: only 吉田 is due, and i1 is kept: no request, and no turn.
    execute(
        migrated_db,
        "UPDATE authority_lookup_attempt SET attempted_at = now() - interval '31 days' "
        'WHERE 個人_id = (SELECT id FROM "個人" WHERE "優先名称" = %s)',
        ("吉田, 桃子",),
    )
    cli = _cli()
    session = SruSession(replies)
    real = ndl.Client
    monkeypatch.setattr(
        cli.ndl,
        "Client",
        lambda _, **kw: real(session, sleep=lambda s: None, clock=lambda: 0.0, **kw),
    )
    holders = []
    decide_one = authority._decide_one
    with psycopg.connect(migrated_db, autocommit=True) as obs:

        def watched(conn, row_id, books, isbns):
            (run_id,) = obs.execute("SELECT max(id) FROM ndl_run").fetchone()
            run_pid = holder_pid(obs, locks.run_key(run_id))
            holders.append((run_pid, holder_pid(obs, locks.NDL)))
            return decide_one(conn, row_id, books, isbns)

        monkeypatch.setattr(authority, "_decide_one", watched)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("LOAD_DSN", migrated_db)
        assert cli.main(["authority"]) == 0
    assert session.isbns() == []
    ((run_pid, ndl_pid),) = holders  # 吉田 only
    assert run_pid is not None and ndl_pid != run_pid
    assert rows(
        migrated_db,
        "SELECT count(*) FROM ndl_turn WHERE run_id = (SELECT max(id) FROM ndl_run)",
    ) == [(0,)]


@pytest.mark.docker
def test_kept_reply_age_and_all(migrated_db):
    """#237: a kept reply 31 days old is requested again and replaced; the
    option to ignore the history requests a kept reply from yesterday too
    (spec "An old reply is requested again", "The option ignores kept
    replies")."""
    load(migrated_db, one_book([P_FUKAZAWA], isbn13(1)))
    with psycopg.connect(migrated_db) as conn:
        authority.store_reply(conn, isbn13(1), [[]])

    def aged(days):
        execute(
            migrated_db,
            "UPDATE authority_reply SET fetched_at = now() - make_interval(days => %s)",
            (days,),
        )

    aged(31)
    session = SruSession()
    lookup(migrated_db, client(session))
    assert session.isbns() == [isbn13(1)]
    assert rows(
        migrated_db,
        "SELECT fetched_at > now() - interval '1 hour', record_count "
        "FROM authority_reply",
    ) == [(True, 0)]
    aged(1)
    session = SruSession()
    lookup(migrated_db, client(session), all_people=True)
    assert session.isbns() == [isbn13(1)]


@pytest.mark.docker
def test_reply_store_round_trips_empty_records(migrated_db):
    """#237: a kept reply comes back as read: records in order, a record
    without creators as [], a reply without records as []; a new reply
    replaces the old one's creators."""
    a = Agent("00960195", "山田, J太", "ヤマダ, Jタ")
    b = Agent("00190555", "深沢, 美潮", None)
    c = Agent("00000003", "吉田, 桃子, 1982-", "ヨシダ, モモコ")
    number = isbn13(1)
    with psycopg.connect(migrated_db) as conn:
        for books in ([[a, b], [], [c]], [], [[]]):
            authority.store_reply(conn, number, books)
            assert authority.kept_replies(conn, [number, isbn13(2)]) == {number: books}
            conn.commit()


@pytest.mark.docker
def test_limit_counts_lookups(migrated_db):
    works = [work(f"W{n}", chr(64 + n)) for n in (1, 2, 3)]
    load(
        migrated_db,
        base(
            [P_YAMADA, P_FUKAZAWA, P_YOSHIDA],
            works,
            [
                volume(f"V{n}", w, 1, [p], isbn13(n))
                for n, (w, p) in enumerate(
                    zip(works, [P_YAMADA, P_FUKAZAWA, P_YOSHIDA], strict=True), 1
                )
            ],
        ),
    )
    attempt(migrated_db, "山田, J太", "review", 10, [isbn13(1)])
    session = SruSession()
    lookup(migrated_db, client(session), limit=2)
    assert sorted(session.isbns()) == [isbn13(2), isbn13(3)]


@pytest.mark.docker
def test_limit_with_everyone_skipped_makes_no_request(migrated_db):
    load(migrated_db, one_book([P_YAMADA, P_FUKAZAWA]))
    for name in ("山田, J太", "深沢, 美潮"):
        attempt(migrated_db, name, "review", 10, [FIXTURE_ISBN])
    session = SruSession({FIXTURE_ISBN: reply()})
    run_id = recorded_run(migrated_db)
    lookup(migrated_db, client(session), limit=1, run_id=run_id)
    assert session.isbns() == []
    assert rows(
        migrated_db,
        "SELECT people_found, people_skipped FROM authority_run WHERE run_id = %s",
        (run_id,),
    ) == [(2, 2)]
    assert summary(migrated_db, run_id).endswith(
        "; 2 skipped (looked up recently); 0 review lines"
    )


@pytest.mark.docker
def test_summary_counts(migrated_db, monkeypatch, tmp_path, capsys):
    """Spec "The summary counts people, not review lines": two set (one with a
    name difference listed), one for review, one without an ISBN (#187)."""
    cli = _cli()
    w = work("W1", "A")
    load(
        migrated_db,
        base(
            [P_YAMADA, P_FUKAZAWA, P_YOSHIDA, P_NOISBN],
            [w],
            [volume("V1", w, 1, [P_YAMADA, P_FUKAZAWA, P_YOSHIDA], isbn13(1))],
        ),
    )
    answer = sru(
        [
            ("00000001", "山田, J太", "ヤマダ, Jタ"),
            ("00000002", "深沢,美潮", "フカザワ, ミシオ"),  # a name difference
        ]
    )
    real = ndl.Client

    def scripted(session, **kw):
        fake = SruSession({isbn13(1): answer})
        return real(fake, sleep=lambda s: None, clock=lambda: 0.0, **kw)

    monkeypatch.setattr(cli.ndl, "Client", scripted)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOAD_DSN", migrated_db)
    assert cli.main(["authority"]) == 0
    assert ids(migrated_db) == {
        "山田, J太": "00000001",
        "深沢, 美潮": "00000002",
        "吉田, 桃子": None,
        "無, 名前": None,
    }
    out = capsys.readouterr().out.splitlines()
    line = (
        "authority: 4 people looked up: 2 set (1 with differences), 1 for review, "
        "1 without an ISBN, 0 failed; 0 skipped (looked up recently); "
        "3 review lines"
    )
    assert line in out
    assert out.index(line) > max(  # after the report lines
        n for n, text in enumerate(out) if text.startswith("report: ")
    )


@pytest.mark.docker
def test_summary_failure_keeps_the_run_outcome(
    migrated_db, monkeypatch, tmp_path, capsys
):
    """The summary is read after the run: a database error there loses the
    line, not the report or the exit status."""
    cli = _cli()
    load(migrated_db, base([P_NOISBN], [], []))

    def broken(conn, run_id):
        raise psycopg.OperationalError("connection dropped")

    monkeypatch.setattr(cli.authority, "summary", broken)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOAD_DSN", migrated_db)
    assert cli.main(["authority"]) == 0
    captured = capsys.readouterr()
    assert "authority: summary unavailable (OperationalError)" in captured.err
    assert any(line.startswith("report: ") for line in captured.out.splitlines())


@pytest.mark.docker
def test_run_record_while_running(migrated_db):
    """Spec "A run in progress can be read" and "Refusals are counted by kind":
    the first 個人 set, the next two to review, and the fourth's ISBN answered
    429, 429, no reply, then 200."""
    import requests

    import locks
    from tests.load.test_locks import gate_client

    four = [P_YAMADA, P_FUKAZAWA, P_YOSHIDA, P_NOISBN]
    works = [work(f"W{n}", chr(64 + n)) for n in range(1, 5)]
    numbers = [isbn13(n) for n in range(1, 5)]
    load(
        migrated_db,
        base(
            four,
            works,
            [
                volume(f"V{n}", works[n - 1], 1, [four[n - 1]], numbers[n - 1])
                for n in range(1, 5)
            ],
        ),
    )
    answers = {
        numbers[0]: [sru([("00000001", "山田, J太", "ヤマダ, Jタ")])],
        numbers[1]: [EMPTY],
        numbers[2]: [EMPTY],
        numbers[3]: [429, 429, requests.Timeout(), EMPTY],
    }
    seen = []
    with psycopg.connect(migrated_db, autocommit=True) as obs:

        class Session:
            def get(self, url, params=None, headers=None, timeout=None):
                isbn = re.search(r"isbn=(\d{13})", params["query"]).group(1)
                if isbn == numbers[3] and len(answers[isbn]) == 4:  # its first
                    seen.append(
                        obs.execute(
                            "SELECT a.people_looked_up, a.people_set, "
                            "a.people_review, r.ended_at, r.requests "
                            "FROM authority_run a "
                            "JOIN ndl_run_status r ON r.id = a.run_id"
                        ).fetchall()
                    )
                answer = answers[isbn].pop(0)
                if isinstance(answer, Exception):
                    raise answer
                if isinstance(answer, int):
                    return Reply(answer)
                return Reply(200, answer)

        c, gate, lock_conn = gate_client(
            migrated_db,
            "load:authority",
            Session(),
            client="load:authority",
            backoff=(0, 0, 0),
        )
        with lock_conn, psycopg.connect(migrated_db) as conn:
            authority.start_run(conn, gate.run.id)
            with locks.ending_run(c):
                authority.run(conn, c, Report(), None, run_id=gate.run.id)
        assert seen == [[(3, 1, 2, None, 3)]]  # the first turn, ended quota
        assert obs.execute(
            "SELECT requests, refused_429, no_reply FROM ndl_run_status"
        ).fetchall() == [(7, 2, 1)]
        assert obs.execute(
            "SELECT people_found, people_looked_up, people_set, people_review "
            "FROM authority_run"
        ).fetchall() == [(4, 4, 1, 3)]


@pytest.mark.docker
def test_attempt_recorded_per_outcome(migrated_db):
    wy, wf, wo, wn = (work(f"W{n}", chr(64 + n)) for n in (1, 2, 3, 4))
    load(
        migrated_db,
        base(
            [P_YAMADA, P_FUKAZAWA, P_YOSHIDA, P_NOISBN],
            [wy, wf, wo, wn],
            [
                volume("V1", wy, 1, [P_YAMADA], isbn13(1)),
                volume("V2", wf, 1, [P_FUKAZAWA], isbn13(2)),
                volume("V3", wf, 2, [P_FUKAZAWA], isbn13(3)),
                volume("V4", wo, 1, [P_YOSHIDA], isbn13(4)),
                volume("V5", wo, 2, [P_YOSHIDA], isbn13(5)),
                volume("V6", wn, 1, [P_NOISBN]),
            ],
        ),
    )
    for n in (1, 2, 3, 4, 5):
        execute(
            migrated_db,
            'UPDATE "体現形" SET publication_date = %s WHERE isbn = %s',
            (dt.date(2000 + n, 1, 1), isbn13(n)),
        )
    session = SruSession(
        {
            isbn13(1): sru([("00960195", "山田, J太", "ヤマダ, Jタ")]),
            isbn13(2): sru(),  # review: no record
            isbn13(3): sru(),
            isbn13(4): sru(),  # read, then the next one fails
            isbn13(5): 500,
        }
    )
    lookup(migrated_db, client(session, backoff=()))
    assert attempts(migrated_db) == {
        "山田, J太": ("set", [isbn13(1)]),
        "深沢, 美潮": ("review", [isbn13(2), isbn13(3)]),
        "吉田, 桃子": ("failed", [isbn13(4)]),
        "無, 名前": ("no-isbn", []),
    }


@pytest.mark.docker
def test_give_up_records_failed_and_leaves_the_rest(migrated_db):
    w, v = work("W1", "A"), work("W2", "B")
    load(
        migrated_db,
        base(
            [P_YAMADA, P_FUKAZAWA],
            [w, v],
            [
                volume("V1", w, 1, [P_YAMADA], isbn13(1)),
                volume("V2", w, 2, [P_YAMADA], isbn13(2)),
                volume("V3", v, 1, [P_FUKAZAWA], isbn13(3)),
            ],
        ),
    )
    for n in (1, 2, 3):
        execute(
            migrated_db,
            'UPDATE "体現形" SET publication_date = %s WHERE isbn = %s',
            (dt.date(2000 + n, 1, 1), isbn13(n)),
        )
    session = SruSession({isbn13(2): 503})
    client_ = client(session, backoff=(), give_up_after=1)
    lookup(migrated_db, client_)
    assert client_.gave_up
    assert session.isbns() == [isbn13(1), isbn13(2)]
    assert attempts(migrated_db) == {"山田, J太": ("failed", [isbn13(1)])}


@pytest.mark.docker
def test_person_given_an_id_meanwhile_writes_no_attempt(migrated_db, monkeypatch):
    load(migrated_db, one_book([P_YAMADA]))
    # Another writer gives the 個人 an ID after the lookup, before the decision.
    session = SruSession({FIXTURE_ISBN: reply()})
    inner = client(session)
    original = inner.get

    def get(endpoint, params):
        body = original(endpoint, params)
        execute(migrated_db, 'UPDATE "個人" SET "典拠ID" = %s', ("00000009",))
        return body

    monkeypatch.setattr(inner, "get", get)
    report = lookup(migrated_db, inner)
    assert report.items == []
    assert ids(migrated_db) == {"山田, J太": "00000009"}
    assert attempts(migrated_db) == {}


@pytest.mark.docker
def test_set_id_is_not_kept_edited_on_reload(migrated_db):
    recs = one_book([P_YAMADA])
    load(migrated_db, recs)
    lookup(migrated_db, client(SruSession({FIXTURE_ISBN: reply()})))
    assert ids(migrated_db) == {"山田, J太": "00960195"}
    with psycopg.connect(migrated_db) as conn:
        report = Report()
        people.step(conn, recs, report)
        conn.commit()
    assert not kinds(report, Kind.KEPT_EDITED)
    assert ids(migrated_db) == {"山田, J太": "00960195"}


def test_authority_review_is_informational():
    assert Kind.AUTHORITY_REVIEW.value == "authority-review"
    assert Kind.AUTHORITY_REVIEW not in FAILING


def test_authority_needs_only_load_dsn(monkeypatch, capsys):
    import importlib.util

    import dotenv

    spec = importlib.util.spec_from_file_location(
        "load_cli_authority_env", REPO / "scripts" / "load" / "__main__.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    called = []
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: called.append(1))
    monkeypatch.delenv("LOAD_DSN", raising=False)
    assert cli.main(["authority"]) == 2
    assert called == []
    assert "LOAD_DSN is required" in capsys.readouterr().err


def test_mise_task():
    import tomllib

    tasks = tomllib.loads((REPO / "mise.toml").read_text())["tasks"]
    task = tasks["load:authority"]
    assert task["description"] == "Link NDL 典拠ID for loaded people (LOAD_DSN)"
    assert task["run"] == "uv run --locked python scripts/load authority"


@pytest.mark.docker
def test_progress_counts_people_looked_up(migrated_db):
    """#190: run reports how many people it has finished to a Progress."""
    load(migrated_db, one_book([P_YAMADA, P_FUKAZAWA]))
    session = SruSession({FIXTURE_ISBN: reply()})
    ndl_client = client(session)
    seen = []

    class Recorder:
        def __setattr__(self, name, value):
            if name == "done":
                seen.append(value)
            object.__setattr__(self, name, value)

    report = Report()
    with psycopg.connect(migrated_db) as conn:
        authority.run(conn, ndl_client, report, None, progress=Recorder())
    assert seen[-1] == 2
    assert seen == sorted(seen)


def _cli():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "load_cli_authority_lock", REPO / "scripts" / "load" / "__main__.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    return cli


@pytest.mark.docker
def test_second_run_exits_while_one_is_in_progress(
    migrated_db, monkeypatch, tmp_path, capsys
):
    """#193: a run that finds another holding the lock exits 3, asking NDL nothing."""
    import locks

    cli = _cli()
    load(migrated_db, one_book([P_YAMADA]))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOAD_DSN", migrated_db)
    asked = []
    monkeypatch.setattr(
        ndl.Client, "get", lambda self, endpoint, params: asked.append(params)
    )
    with psycopg.connect(migrated_db, autocommit=True) as other:
        assert locks.try_lock(other, locks.AUTHORITY)
        assert cli.main(["authority", "--limit", "5"]) == 3
    assert "another load:authority run is in progress" in capsys.readouterr().err
    assert asked == []
    assert not list((tmp_path / "data" / "review").glob("load-*.csv"))


@pytest.mark.docker
def test_lock_is_released_when_the_run_ends(migrated_db, monkeypatch, tmp_path):
    """#193: after a run, the next one (or anyone) can take the lock."""
    import locks

    cli = _cli()
    load(migrated_db, one_book([P_YAMADA]))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOAD_DSN", migrated_db)
    monkeypatch.setattr(ndl.Client, "get", lambda self, endpoint, params: None)
    assert cli.main(["authority", "--limit", "5"]) == 0
    with psycopg.connect(migrated_db, autocommit=True) as other:
        assert locks.try_lock(other, locks.AUTHORITY)


@pytest.mark.docker
def test_authority_yields_within_a_person(migrated_db, monkeypatch, tmp_path, capsys):
    """#237: a worker that queues during a 個人's first request takes the turn
    after that person's third reply; the other two ISBNs follow in the
    loader's next turn, and the 個人 is decided once all five replies are in.
    The wait shows on the progress lines, and one INFO line logs the take
    after it (spec ingestion/airtable-loaders, "An authority lookup yields
    within a person", "The wait is shown and logged once")."""
    import functools
    import time

    from tests.load.test_locks import (
        Background,
        ScriptedSession,
        gate_client,
        wait_for_waiters,
    )
    from tests.load.test_ndl import worker_dsn

    cli = _cli()
    w1, w2 = work("W1", "A"), work("W2", "B")
    numbers = [isbn13(n) for n in range(1, 7)]
    load(
        migrated_db,
        base(
            [P_YAMADA, P_FUKAZAWA],
            [w1, w2],
            [volume(f"V{n}", w1, n, [P_YAMADA], numbers[n - 1]) for n in range(1, 6)]
            + [volume("V6", w2, 1, [P_FUKAZAWA], numbers[5])],
        ),
    )
    for n, number in enumerate(numbers[:5], start=1):  # 山田's in this order
        execute(
            migrated_db,
            'UPDATE "体現形" SET publication_date = %s WHERE isbn = %s',
            (dt.date(2001, 1, n), number),
        )
    events: list = []
    yamada_id: list = []  # 山田's 典拠ID as each request is sent
    workers: list = []
    wc, wgate, w_conn = gate_client(
        worker_dsn(migrated_db),
        "worker",
        ScriptedSession("W", [], events),
        client="discover",
    )

    def worker_turn():
        with psycopg.connect(migrated_db, autocommit=True) as watch:
            wgate.take(wc)
            events.append("worker-granted")
            wait_for_waiters(watch, 1)  # the loader waits for its next turn
            time.sleep(0.4)  # several progress intervals
            events.append("worker-released")
            wgate.close()

    with psycopg.connect(migrated_db, autocommit=True) as obs, w_conn:

        class Session(SruSession):
            def get(self, url, params=None, headers=None, timeout=None):
                events.append(re.search(r"isbn=(\d{13})", params["query"]).group(1))
                yamada_id.append(ids(migrated_db)["山田, J太"])
                if not workers:
                    workers.append(Background(worker_turn))
                    wait_for_waiters(obs, 1)
                return super().get(url, params, headers, timeout)

        yamada = sru([("00000001", "山田, J太", "ヤマダ, Jタ")])
        real = ndl.Client

        def scripted(session, **kw):
            fake = Session(dict.fromkeys(numbers[:5], yamada))
            return real(fake, sleep=lambda s: None, clock=lambda: 0.0, **kw)

        monkeypatch.setattr(cli.ndl, "Client", scripted)
        monkeypatch.setattr(
            cli.progress,
            "Progress",
            functools.partial(cli.progress.Progress, interval=0.05),
        )
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("LOAD_DSN", migrated_db)
        assert cli.main(["authority"]) == 0
        assert workers[0].join(5) and workers[0].error is None
        turns, waited, held, options, state = obs.execute(
            "SELECT turns, waited, held, options, state FROM ndl_run_status "
            "WHERE client = 'load:authority'"
        ).fetchone()
    assert events == [
        *numbers[:3],
        "worker-granted",
        "worker-released",
        *numbers[3:],
    ]
    assert yamada_id == [None] * 5 + ["00000001"]  # decided from all five
    assert ids(migrated_db)["山田, J太"] == "00000001"
    assert (turns, options, state) == (2, {"limit": None, "all": False}, "finished")
    assert waited > dt.timedelta(0) and held > dt.timedelta(0)
    lines = capsys.readouterr().err.splitlines()
    assert sum("INFO load:authority: took the NDL lock after" in s for s in lines) == 1
    assert not any("released the NDL lock" in s for s in lines)
    waiting = [s for s in lines if "; waiting for the NDL lock since" in s]
    assert len(waiting) >= 2

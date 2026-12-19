"""NDL isbn= lookup and `discover capture-isbn` (#83). A fake session stands in
for NDL: no test sends a request. Parsing against the live fixtures is added
once the owner has captured them."""

import importlib.util
from pathlib import Path

import pytest

import ndl

_SPEC = importlib.util.spec_from_file_location(
    "discover_cli",
    Path(__file__).resolve().parents[2] / "scripts" / "discover" / "__main__.py",
)
discover_main = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(discover_main)

GOOD = ("9784065000007", "9784065000014", "9784065000021")
EMPTY = (
    b'<rss xmlns:openSearch="http://a9.com/-/spec/opensearchrss/1.0/">'
    b"<channel><openSearch:totalResults>0</openSearch:totalResults>"
    b"</channel></rss>"
)


class Reply:
    def __init__(self, body, status=200):
        self.content, self.status_code, self.headers = body, status, {}


class FakeSession:
    def __init__(self, body=EMPTY):
        self.body, self.calls = body, []

    def get(self, endpoint, params, headers, timeout):
        self.calls.append((endpoint, params))
        return Reply(self.body)


class FakeLockConn:
    """A lock connection that grants every advisory lock and records them."""

    autocommit = True

    def __init__(self, free=True):
        self.free, self.statements = free, []

    def execute(self, sql, params=None):
        self.statements.append((sql, params))
        return self

    def fetchone(self):
        return (self.free,)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass


def client(session):
    return ndl.Client(session, min_interval=0, sleep=lambda s: None)


def test_isbn_search_one_request():
    session = FakeSession()
    assert client(session).isbn_search(GOOD[0]) == []
    assert session.calls == [(ndl.ENDPOINT, {"isbn": GOOD[0], "cnt": ndl.PAGE})]


def test_isbn_search_unreadable_raises():
    c = client(FakeSession(b"<html>"))
    with pytest.raises(ndl.Unreadable):
        c.isbn_search(GOOD[0])
    assert c.failures == 1


def test_capture_refuses_four_isbns():
    with pytest.raises(SystemExit) as stop:
        discover_main.parse(["capture-isbn", "--out", "x", *GOOD, GOOD[0]])
    assert stop.value.code == 2


def test_capture_refuses_invalid_isbn_before_the_lock(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOAD_DSN", "postgresql://x/y")
    conn = FakeLockConn()
    args = discover_main.parse(
        ["capture-isbn", "--out", str(tmp_path), "9784065000008"]
    )
    assert discover_main.run_capture(args, client(FakeSession()), lambda dsn: conn) == 2
    assert "9784065000008" in capsys.readouterr().err
    assert conn.statements == []


def test_capture_requires_load_dsn(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("LOAD_DSN", raising=False)
    args = discover_main.parse(["capture-isbn", "--out", str(tmp_path), GOOD[0]])
    assert discover_main.run_capture(args, client(FakeSession()), None) == 2
    assert "LOAD_DSN" in capsys.readouterr().err


def test_capture_writes_raw_bodies_under_one_lock(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOAD_DSN", "postgresql://x/y")
    events, conn = [], FakeLockConn()

    class Session(FakeSession):
        def get(self, endpoint, params, headers, timeout):
            events.append(("get", params["isbn"]))
            return super().get(endpoint, params, headers, timeout)

    session = Session()
    paced = ndl.Client(
        session,
        min_interval=30,
        sleep=lambda s: events.append(("sleep", s)),
        clock=lambda: 0.0,
    )
    args = discover_main.parse(["capture-isbn", "--out", str(tmp_path), *GOOD[:2]])
    assert discover_main.run_capture(args, paced, lambda dsn: conn) == 0
    for isbn in GOOD[:2]:
        assert (tmp_path / f"ndl-isbn-{isbn}.xml").read_bytes() == EMPTY
    # the lock was taken first: spacing starts at the take, before request one
    assert events[0] == ("sleep", 30.0)
    assert [e[1] for e in events if e[0] == "get"] == list(GOOD[:2])
    out = capsys.readouterr().out
    assert out.count("took the NDL lock") == 1
    assert out.count("released the NDL lock") == 1
    taken = [p for sql, p in conn.statements if "pg_try_advisory_lock" in sql]
    assert taken == [("ndl",)]  # one take, and never the loaders' lock


def test_capture_lock_held_sends_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOAD_DSN", "postgresql://x/y")
    waits = []
    monkeypatch.setattr(discover_main.locks, "try_lock", lambda conn, name: False)
    monkeypatch.setattr(
        discover_main.locks,
        "lock",
        lambda conn, name, timeout=None: waits.append((name, timeout)) or False,
    )
    session, out_dir = FakeSession(), tmp_path / "new"
    args = discover_main.parse(["capture-isbn", "--out", str(out_dir), GOOD[0]])
    assert (
        discover_main.run_capture(args, client(session), lambda dsn: FakeLockConn())
        == 1
    )
    assert waits == [("ndl", discover_main.WAIT)]
    assert session.calls == []
    assert not out_dir.exists()
    assert "took the NDL lock" not in capsys.readouterr().out


def test_capture_releases_when_a_request_raises(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOAD_DSN", "postgresql://x/y")

    class Boom(FakeSession):
        def get(self, *a, **kw):
            raise RuntimeError("boom")

    args = discover_main.parse(["capture-isbn", "--out", str(tmp_path), GOOD[0]])
    with pytest.raises(RuntimeError):
        discover_main.run_capture(args, client(Boom()), lambda dsn: FakeLockConn())
    out = capsys.readouterr().out
    assert out.index("took the NDL lock") < out.index("released the NDL lock")


def test_capture_saves_only_a_readable_reply(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOAD_DSN", "postgresql://x/y")
    args = discover_main.parse(["capture-isbn", "--out", str(tmp_path), GOOD[0]])
    rc = discover_main.run_capture(
        args, client(FakeSession(b"<html>")), lambda dsn: FakeLockConn()
    )
    assert rc == 1
    assert list(tmp_path.iterdir()) == []
    assert GOOD[0] in capsys.readouterr().err


def test_capture_one_request_per_isbn_and_names_each_refusal(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("LOAD_DSN", "postgresql://x/y")

    class Session(FakeSession):
        def get(self, endpoint, params, headers, timeout):
            super().get(endpoint, params, headers, timeout)
            if len(self.calls) == 2:
                return Reply(b"slow down", 429)
            return Reply(self.body)

    session = Session()
    # a client with the default back-off: capture must still never retry
    args = discover_main.parse(["capture-isbn", "--out", str(tmp_path), *GOOD])
    rc = discover_main.run_capture(args, client(session), lambda dsn: FakeLockConn())
    assert rc == 1
    assert [p["isbn"] for _, p in session.calls] == list(GOOD)
    assert (tmp_path / f"ndl-isbn-{GOOD[0]}.xml").exists()
    assert not (tmp_path / f"ndl-isbn-{GOOD[1]}.xml").exists()
    assert (tmp_path / f"ndl-isbn-{GOOD[2]}.xml").exists()
    err = capsys.readouterr().err
    assert f"{GOOD[1]}: HTTP 429" in err
    assert err.count("HTTP 429") == 1


def test_capture_after_a_long_named_wait_sends_no_more(tmp_path, monkeypatch, capsys):
    """#237: a wait over an hour stops the client; the ISBNs left are "not
    sent", never "no reply"."""
    monkeypatch.setenv("LOAD_DSN", "postgresql://x/y")

    class Session(FakeSession):
        def get(self, endpoint, params, headers, timeout):
            super().get(endpoint, params, headers, timeout)
            reply = Reply(b"slow down", 429)
            reply.headers = {"Retry-After": "7200"}
            return reply

    session = Session()
    args = discover_main.parse(["capture-isbn", "--out", str(tmp_path), *GOOD[:2]])
    rc = discover_main.run_capture(args, client(session), lambda dsn: FakeLockConn())
    assert rc == 1
    assert len(session.calls) == 1
    err = capsys.readouterr().err
    assert f"not sent for {GOOD[1]}: NDL asked to wait 7200 s" in err
    assert f"no reply for {GOOD[0]}" in err
    assert f"no reply for {GOOD[1]}" not in err


def test_parse_reads_creator_reading_series_issued():
    # Live reply, 2026-12-14 (fixtures/README.md).
    body = (Path(__file__).parent / "fixtures" / "ndl-isbn-wanted.xml").read_bytes()
    (found,) = ndl.parse(body)
    assert found.title == "サチとユーカ"
    assert found.volume == "3"
    assert found.publisher == "少年画報社"
    assert found.isbns == {"9784785980597"}
    assert found.creators == ("詩原, ヒロ",)
    assert found.title_reading == "サチ ト ユーカ"
    # Trap 1: this is the label (YKコミックス), not a シリーズ.
    assert found.series_title == "YKコミックス"
    assert found.record_id == "https://ndlsearch.ndl.go.jp/books/R100000002-I034383003"
    # Trap 2: a partial date; the processor must pass it as NULL (ruling F5).
    assert found.issued == "2025.11"

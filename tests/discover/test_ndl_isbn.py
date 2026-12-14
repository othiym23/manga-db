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
    session, conn = FakeSession(), FakeLockConn()
    args = discover_main.parse(["capture-isbn", "--out", str(tmp_path), *GOOD[:2]])
    assert discover_main.run_capture(args, client(session), lambda dsn: conn) == 0
    for isbn in GOOD[:2]:
        assert (tmp_path / f"ndl-isbn-{isbn}.xml").read_bytes() == EMPTY
    assert [p["isbn"] for _, p in session.calls] == list(GOOD[:2])
    out = capsys.readouterr().out
    assert out.count("took the NDL lock") == 1
    assert out.count("released the NDL lock") == 1
    taken = [p for sql, p in conn.statements if "pg_try_advisory_lock" in sql]
    assert taken == [("ndl",)]  # one take, and never the loaders' lock

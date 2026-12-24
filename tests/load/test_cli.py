import ast
import builtins
import copy as copy_mod
import csv
import importlib.util
import json
import types
from pathlib import Path

import dotenv
import psycopg
import pytest
import requests

import config
import source
import storage
from tests.load.conftest import REPO, fake_base, rec
from report import Kind

LOAD = REPO / "scripts" / "load"
MODULES = sorted(p.name for p in LOAD.glob("*.py"))


@pytest.mark.parametrize("filename", MODULES)
def test_import_does_not_touch_env(filename, monkeypatch):
    touched: list[str] = []
    real_open = builtins.open

    def spy_open(file, *args, **kwargs):
        touched.append(str(file))
        return real_open(file, *args, **kwargs)

    def spy_dotenv(*args, **kwargs):
        touched.append("load_dotenv")
        return False

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(dotenv, "load_dotenv", spy_dotenv)
    monkeypatch.delenv("AIRTABLE_PAT", raising=False)
    monkeypatch.delenv("BASE_ID", raising=False)
    spec = importlib.util.spec_from_file_location(
        "probe_" + Path(filename).stem, LOAD / filename
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert not [p for p in touched if ".env" in p or p == "load_dotenv"]


@pytest.fixture
def cli():
    spec = importlib.util.spec_from_file_location("load_cli", LOAD / "__main__.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_modules_present():
    assert {"__main__.py", "config.py", "report.py", "db.py", "source.py"} <= set(
        MODULES
    )


def test_config_values():
    import config

    assert config.COUNTRY_MAP["日本"] == "jp"
    assert config.LANGUAGE_FOR_COUNTRY["uk"] == "en"
    assert "fr" not in config.LANGUAGE_FOR_COUNTRY
    assert config.IMPRINT_EDITION["Hero Bunko"] == "文庫版"
    assert config.ENGLISH_EDITIONS[("めぞん一刻", "Collector’s Edition")] == "ワイド版"
    assert config.ENGLISH_EDITIONS[("めぞん一刻", "Collector's Edition")] == "ワイド版"
    assert "s-manga.net" in config.JP_EGRESS_HOSTS


def test_source_fetch_sorts_by_id():
    class Table:
        def all(self):
            return [rec("3"), rec("1"), rec("2")]

    class Api:
        def table(self, base, table_id):
            assert (base, table_id) == ("appX", "tblcutLTtqrybBlGz")
            return Table()

    out = source.fetch(Api(), "appX", ["出版社"])
    assert [r["id"][-1] for r in out["出版社"]] == ["1", "2", "3"]


def test_isbn_needs_only_load_dsn(cli, monkeypatch, capsys):
    called = []
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: called.append(1))
    monkeypatch.delenv("LOAD_DSN", raising=False)
    assert cli.main(["isbn"]) == 2
    assert called == []
    assert "LOAD_DSN is required" in capsys.readouterr().err


def test_credentials_stay_out_of_output(cli, tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("AIRTABLE_PAT", "patSENTINEL123")
    monkeypatch.setenv("BASE_ID", "appSENTINEL")
    monkeypatch.setenv("STORAGE_URL", "http://127.0.0.1:1/storage/v1")
    monkeypatch.setenv("STORAGE_SERVICE_KEY", "skSENTINEL")
    # The real Uploader runs: its bucket check sends the key (issue #153).
    sent = []

    def bucket_ok(self, url, headers=None, **kw):
        sent.append(headers)
        return types.SimpleNamespace(status_code=200)

    monkeypatch.setattr(requests.Session, "get", bucket_ok)
    monkeypatch.setenv(
        "LOAD_DSN", "postgresql://postgres:pwSENTINEL@127.0.0.1:1/postgres"
    )
    monkeypatch.setattr(
        source, "fetch", lambda *a, **k: pytest.fail("fetched before the connect")
    )
    status = cli.main(["load", "--only", "出版社"])
    assert status == 1  # the database is unreachable: no Airtable request (#135)
    seen = capsys.readouterr()
    text = seen.out + seen.err
    assert "127.0.0.1:1" in text
    assert sent and all("skSENTINEL" in h["Authorization"] for h in sent)
    # The run still writes its coverage summary, saying why it stopped.
    (summary_path,) = (tmp_path / "data" / "review").glob("coverage-*.json")
    written = json.loads(summary_path.read_text(encoding="utf-8"))
    assert written["failed_step"] == "database unreachable"
    assert written["exit_status"] == 1 and written["tables"] == {}
    assert written["partial"] is True and written["images"] is True
    for path in tmp_path.rglob("*"):
        if path.is_file():
            text += path.read_text(encoding="utf-8", errors="replace")
    for sentinel in ("patSENTINEL", "pwSENTINEL", "skSENTINEL"):
        assert sentinel not in text


class _FakeConn:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def rollback(self):
        pass

    def commit(self):
        pass

    def close(self):
        pass


def test_failed_step_prints_the_database_message(cli, tmp_path, capsys, monkeypatch):
    # Issue #127: "failed (CheckViolation)" alone is undiagnosable. The failed
    # step's tables are discarded, the later ones not run (D6).
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("AIRTABLE_PAT", "pat")
    monkeypatch.setenv("BASE_ID", "app")
    monkeypatch.setenv("LOAD_DSN", "postgresql://u:pw@127.0.0.1:1/postgres")
    monkeypatch.setenv("STORAGE_URL", "http://127.0.0.1:1/storage/v1")
    monkeypatch.setenv("STORAGE_SERVICE_KEY", "sk")
    monkeypatch.setattr(storage.Uploader, "check_bucket", lambda self, bucket: None)
    counts = {"紙単行本": 2, "書籍": 1, "同人誌": 1}
    fetched = {
        t: [rec(f"{t}{i}") for i in range(counts.get(t, 0))]
        for t in config.AIRTABLE_TABLES
    }
    monkeypatch.setattr(source, "fetch", lambda api, base, tables: fetched)
    monkeypatch.setattr(cli.db, "connect", lambda dsn: _FakeConn())

    def boom(conn, records, report, **kw):
        raise psycopg.errors.CheckViolation(
            "体現形 1 does not match シリーズ 2 publisher"
        )

    monkeypatch.setitem(cli.STEPS, "紙単行本", boom)
    monkeypatch.setitem(cli.STEPS, "書籍", boom)
    assert cli.main(["load", "--only", "紙単行本", "書籍", "同人誌"]) == 1
    seen = capsys.readouterr()
    assert "failed (CheckViolation)" in seen.err
    assert "体現形 1 does not match シリーズ 2 publisher" in seen.err
    assert "紙単行本: 2 fetched; 2 discarded (step failed)" in seen.out
    assert "書籍: 1 fetched; 1 discarded (step failed)" in seen.out
    (path,) = (tmp_path / "data" / "review").glob("coverage-*.json")
    text = path.read_text(encoding="utf-8")
    summary = json.loads(text)
    assert summary["failed_step"] == "紙単行本+書籍"
    assert summary["tables"]["紙単行本"]["discarded"] == 2
    assert summary["tables"]["書籍"]["discarded"] == 1
    assert summary["tables"]["同人誌"]["not_run"] == 1
    assert summary["unaccounted"] == []
    for table in ("紙単行本", "書籍", "同人誌"):
        for r in fetched[table]:
            assert r["id"] not in seen.out and r["id"] not in text


def test_missing_storage_env_exits_2_before_fetching(cli, monkeypatch, capsys):
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("LOAD_DSN", "postgresql://u:p@127.0.0.1:1/postgres")
    monkeypatch.delenv("STORAGE_URL", raising=False)
    monkeypatch.delenv("STORAGE_SERVICE_KEY", raising=False)

    def no_fetch(*a, **k):
        raise AssertionError("fetched before checking Storage")

    monkeypatch.setattr(source, "fetch", no_fetch)
    assert cli.main(["load"]) == 2
    assert "STORAGE_URL" in capsys.readouterr().err


def test_failed_storage_check_exits_2_before_fetching(cli, monkeypatch, capsys):
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("LOAD_DSN", "postgresql://u:p@127.0.0.1:1/postgres")
    monkeypatch.setenv("STORAGE_URL", "http://127.0.0.1:1/storage/v1")
    monkeypatch.setenv("STORAGE_SERVICE_KEY", "skSENTINEL")

    def refuse(self, bucket):
        raise RuntimeError(f"Storage bucket {bucket}: HTTP 400 (Unauthorized)")

    monkeypatch.setattr(storage.Uploader, "check_bucket", refuse)
    monkeypatch.setattr(
        source, "fetch", lambda *a, **k: pytest.fail("fetched before the check")
    )
    assert cli.main(["load"]) == 2
    err = capsys.readouterr().err
    assert "HTTP 400" in err and "skSENTINEL" not in err


def test_no_images_needs_no_storage_env(cli, monkeypatch, capsys):
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("LOAD_DSN", "postgresql://u:p@127.0.0.1:1/postgres")
    monkeypatch.setenv("AIRTABLE_PAT", "x")
    monkeypatch.setenv("BASE_ID", "y")
    monkeypatch.delenv("STORAGE_URL", raising=False)
    monkeypatch.setattr(source, "fetch", lambda api, b, tables: {t: [] for t in tables})
    cli.main(["load", "--no-images", "--only", "出版社"])
    assert "--no-images" in capsys.readouterr().err


def test_only_keeps_load_order(cli, monkeypatch, capsys):
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("LOAD_DSN", "postgresql://u:p@127.0.0.1:1/postgres")
    monkeypatch.setenv("AIRTABLE_PAT", "x")
    monkeypatch.setenv("BASE_ID", "y")
    seen = []

    def fake_fetch(api, base_id, tables):
        seen.append(list(tables))
        return {t: [] for t in tables}

    monkeypatch.setattr(source, "fetch", fake_fetch)
    monkeypatch.setattr(cli.db, "connect", lambda dsn: FakeConn())
    monkeypatch.setattr(cli, "STEPS", {})  # only the fetch is looked at
    cli.main(["load", "--no-images", "--only", "紙単行本", "出版社"])
    assert seen == [list(config.AIRTABLE_TABLES)]


class FakeConn:
    def __init__(self):
        self.commits = self.rollbacks = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


def marking(*tables):
    """A fake step that marks every fetched record of its tables loaded."""

    def step(conn, all_records, report):
        for table in tables:
            for r in all_records[table]:
                report.mark_loaded(table, r["id"])

    return step


def summary(tmp_path) -> dict:
    """The newest coverage summary."""
    path = max((tmp_path / "data" / "review").glob("coverage-*.json"))
    return json.loads(path.read_text(encoding="utf-8"))


def run_with_steps(cli, monkeypatch, tmp_path, steps, only, fake_fetch=True):
    """Run load --no-images with these steps: --only `only`, or, when `only`
    is empty, a full run with --allow-skips."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("LOAD_DSN", "postgresql://u:p@127.0.0.1:1/postgres")
    monkeypatch.setenv("AIRTABLE_PAT", "x")
    monkeypatch.setenv("BASE_ID", "y")
    conn = FakeConn()
    monkeypatch.setattr(cli.db, "connect", lambda dsn: conn)
    if fake_fetch:
        monkeypatch.setattr(
            source,
            "fetch",
            lambda api, base, tables: {t: [rec("1")] for t in tables},
        )
    monkeypatch.setattr(cli, "STEPS", steps)
    scope = ["--only", *only] if only else ["--allow-skips"]
    return cli.main(["load", "--no-images", *scope]), conn


def test_retried_step_reports_its_items_once(cli, monkeypatch, tmp_path):
    import psycopg

    calls = []

    def flaky(conn, all_records, report):
        report.add(Kind.SKIPPED, "出版社", "recX")
        calls.append(1)
        if len(calls) == 1:
            # Review Focus 4: the failed attempt's loaded set must not count.
            report.mark_loaded("出版社", rec("1")["id"])
            raise psycopg.errors.SerializationFailure("retry me")

    status, conn = run_with_steps(
        cli, monkeypatch, tmp_path, {"出版社": flaky}, ["出版社"]
    )
    assert len(calls) == 2
    assert conn.rollbacks == 1
    csvs = list((tmp_path / "data" / "review").glob("load-*.csv"))
    assert len(csvs) == 1
    text = csvs[0].read_text(encoding="utf-8")
    assert text.count("recX") == 1
    unaccounted = [
        r for r in csv.DictReader(text.splitlines()) if r["kind"] == "unaccounted"
    ]
    assert [r["source_record"] for r in unaccounted] == [rec("1")["id"]]
    assert status == 1  # the one SKIPPED item fails the run


def test_report_titles_come_from_the_primary_field(cli, monkeypatch, tmp_path):
    def step(conn, all_records, report):
        report.add(Kind.SKIPPED, "紙単行本", all_records["紙単行本"][0]["id"])

    monkeypatch.setattr(
        source,
        "fetch",
        lambda api, base, tables: {
            t: [rec("1", **{config.PRIMARY_FIELD[t]: f" {t} title "})] for t in tables
        },
    )
    run_with_steps(cli, monkeypatch, tmp_path, {"紙単行本": step}, ["紙単行本"], False)
    (path,) = (tmp_path / "data" / "review").glob("load-*.csv")
    rows = list(csv.reader(path.read_text(encoding="utf-8").splitlines()))
    assert rows[0][-1] == "title"
    assert rows[1][-1] == "紙単行本 title"


def test_primary_fields_match_the_airtable_schema():
    import json

    schema = json.loads((REPO / "airtable_schema.json").read_text(encoding="utf-8"))
    by_id = {t["id"]: t for t in schema["tables"]}
    tables = {
        **config.AIRTABLE_TABLES,
        **{name: tid for name, (tid, _) in config.EXCLUDED_TABLES.items()},
    }
    for name, table_id in tables.items():
        table = by_id[table_id]
        (primary,) = [f for f in table["fields"] if f["id"] == table["primaryFieldId"]]
        assert config.PRIMARY_FIELD[name] == primary["name"]


def test_step_receives_every_fetched_table(cli, monkeypatch, tmp_path, capsys):
    seen = []

    def step(conn, all_records, report):
        seen.append(sorted(all_records))
        marking("stores")(conn, all_records, report)

    def no_read(*a, **k):
        pytest.fail("a partial run read the table list or the extra tables")

    # Review Focus 5: a field the committed schema lacks is reported once per
    # (table, field), with its record count, and changes no exit status.
    monkeypatch.setattr(
        source,
        "fetch",
        lambda api, base, tables: {
            t: [rec(n, **{"Pinned?": True}) for n in "12"] if t == "stores" else []
            for t in tables
        },
    )
    monkeypatch.setattr(source, "base_tables", no_read)
    monkeypatch.setattr(source, "fetch_titles", no_read)
    status, _ = run_with_steps(
        cli, monkeypatch, tmp_path, {"stores": step}, ["stores"], False
    )
    assert seen == [sorted(config.AIRTABLE_TABLES)]
    assert status == 0
    assert "coverage (partial):" in capsys.readouterr().out
    result = summary(tmp_path)
    assert result["partial"] is True
    assert list(result["tables"]) == ["stores"]
    assert result["unknown_fields"] == [
        {"field": "Pinned?", "records": 2, "table": "stores"}
    ]
    (path,) = (tmp_path / "data" / "review").glob("load-*.csv")
    rows = [
        (r["source_table"], r["target"], r["detail"])
        for r in csv.DictReader(path.read_text(encoding="utf-8").splitlines())
        if r["kind"] == "unknown-field"
    ]
    assert rows == [("stores", "Pinned?", "not in airtable_schema.json: 2 records")]


def _constants(path: Path) -> set[str]:
    """The string constants of a module, docstrings excluded."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docstrings.add(id(first.value))
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    }


def test_every_schema_field_is_read_or_ignored():
    import fields

    schema = fields.load_schema()
    assert fields.uncovered(schema) == []
    for table in fields.READ:
        assert not fields.READ[table] & set(fields.IGNORED.get(table, {})), table

    def edited(change):
        copy = copy_mod.deepcopy(schema)
        tid = config.AIRTABLE_TABLES["出版社"]
        (table,) = [t for t in copy["tables"] if t["id"] == tid]
        change(table["fields"])
        return copy

    new = {"id": "fldNEW", "name": "新しい欄", "type": "singleLineText"}
    assert fields.uncovered(edited(lambda f: f.append(new))) == [("出版社", "新しい欄")]

    def drop(f):
        f[:] = [x for x in f if x["name"] != "会社名"]

    assert fields.uncovered(edited(drop)) == [("出版社", "会社名")]
    # A stale READ guard (D4): each name is named by some loader module.
    named = set().union(
        *(_constants(p) for p in LOAD.glob("*.py") if p.name != "fields.py")
    )
    stale = sorted((t, f) for t, names in fields.READ.items() for f in names - named)
    assert stale == []


@pytest.mark.parametrize("only", [["書籍", "紙単行本"], ["書籍"]])
def test_shared_step_runs_once(cli, monkeypatch, tmp_path, capsys, only):
    # One step function under two table names runs once per run (ruling R11),
    # and it reads both tables even for `--only 書籍`, so both are counted
    # (issue #151).
    calls = []

    def both(conn, all_records, report):
        calls.append(1)
        marking("紙単行本", "書籍")(conn, all_records, report)

    steps = {"紙単行本": both, "書籍": both}
    status, conn = run_with_steps(cli, monkeypatch, tmp_path, steps, only)
    assert len(calls) == 1
    assert conn.commits == 1
    assert status == 0
    out = capsys.readouterr().out
    assert "紙単行本: 1 records read" in out
    assert "書籍: 1 records read" in out


def test_unaccounted_records_fail_even_with_allow_skips(
    cli, monkeypatch, tmp_path, capsys
):
    # 作品's step marks nothing, and the base has a table nobody loads: both
    # are unaccounted, and --allow-skips does not hide them.
    monkeypatch.setattr(
        source,
        "fetch",
        lambda api, base, tables: {
            t: [rec("1", **{config.PRIMARY_FIELD[t]: f"{t}の題"})] for t in tables
        },
    )
    new = rec("N1", Name="新しい行")
    other = rec("N2", Name="別の行")
    # Listed in reverse id order: the coverage lines follow table id.
    fake_base(
        monkeypatch,
        extra={"新しい表": [new], "別の表": [other]},
        unknown=[
            source.BaseTable("tblNEW00000000001", "新しい表", "Name"),
            source.BaseTable("tblAAA00000000001", "別の表", "Name"),
        ],
    )
    steps = {t: marking(t) for t in config.AIRTABLE_TABLES}
    steps["作品"] = lambda conn, all_records, report: None
    status, _ = run_with_steps(cli, monkeypatch, tmp_path, steps, [], False)
    assert status == 1
    out = capsys.readouterr().out
    assert f"unaccounted: 作品 {rec('1')['id']} 作品の題" in out
    assert f"unaccounted: 新しい表 {new['id']} 新しい行" in out
    assert out.index("unaccounted: 別の表") < out.index("unaccounted: 新しい表")
    (path,) = (tmp_path / "data" / "review").glob("load-*.csv")
    rows = [
        (r["source_table"], r["source_record"], r["title"])
        for r in csv.DictReader(path.read_text(encoding="utf-8").splitlines())
        if r["kind"] == "unaccounted"
    ]
    assert sorted(rows) == [
        ("作品", rec("1")["id"], "作品の題"),
        ("別の表", other["id"], "別の行"),
        ("新しい表", new["id"], "新しい行"),
    ]


def test_table_list_refused_stops_before_loading(cli, monkeypatch, tmp_path, capsys):
    # Review Focus 1: a token without schema.bases:read stops a full run
    # before any step, naming the scope.
    response = requests.Response()
    response.status_code = 403

    def refused(api, base_id):
        raise requests.HTTPError("403 Client Error", response=response)

    def no_fetch(*a, **k):
        pytest.fail("records were fetched")

    monkeypatch.setattr(source, "base_tables", refused)
    monkeypatch.setattr(source, "fetch", no_fetch)
    ran = []
    steps = {t: lambda conn, r, rep: ran.append(1) for t in config.AIRTABLE_TABLES}
    status, _ = run_with_steps(cli, monkeypatch, tmp_path, steps, [], False)
    assert status == 2
    assert ran == []
    err = capsys.readouterr().err
    assert "schema.bases:read" in err and "HTTP 403" in err


def test_missing_airtable_token_exits_2_before_connecting(cli, monkeypatch, capsys):
    # Issue #135: a bare KeyError traceback, after the Airtable fetch.
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("LOAD_DSN", "postgresql://u:p@127.0.0.1:1/postgres")
    monkeypatch.delenv("AIRTABLE_PAT", raising=False)
    monkeypatch.setenv("BASE_ID", "y")
    monkeypatch.setattr(
        cli.db, "connect", lambda dsn: pytest.fail("connected before the check")
    )
    assert cli.main(["load", "--no-images"]) == 2
    assert "AIRTABLE_PAT" in capsys.readouterr().err


def test_airtable_http_error_is_reported_without_a_traceback(
    cli, monkeypatch, tmp_path, capsys
):
    # Issue #135: a record fetch refused (or failing) exits cleanly, naming
    # only the status code.
    response = requests.Response()
    response.status_code = 503

    def fails(api, base, tables):
        raise requests.HTTPError(
            "503 for https://api.airtable.com/pat", response=response
        )

    monkeypatch.setattr(source, "fetch", fails)
    steps = {t: lambda conn, r, rep: None for t in config.AIRTABLE_TABLES}
    status, _ = run_with_steps(cli, monkeypatch, tmp_path, steps, ["出版社"], False)
    assert status == 1
    err = capsys.readouterr().err
    assert "HTTP 503" in err and "airtable.com" not in err


def test_ledger_contract_error_fails_the_step_not_the_run(
    cli, monkeypatch, tmp_path, capsys
):
    # Issue #137: a ValueError from ledger.apply ended the run with a
    # traceback and no summary.
    import ledger

    def boom(conn, records, report):
        raise ledger.ContractError("duplicate source/target")

    steps = {t: lambda conn, r, rep: None for t in config.AIRTABLE_TABLES}
    steps["出版社"] = boom
    status, _ = run_with_steps(cli, monkeypatch, tmp_path, steps, ["出版社", "stores"])
    assert status == 1
    assert "出版社: failed: duplicate source/target" in capsys.readouterr().err
    assert summary(tmp_path)["failed_step"] == "出版社"


@pytest.mark.parametrize("value", ["0", "-3", "x"])
def test_isbn_limit_must_be_positive(cli, value, capsys):
    with pytest.raises(SystemExit) as exit_:
        cli.main(["isbn", "--limit", value])
    assert exit_.value.code == 2
    assert "positive integer" in capsys.readouterr().err


def test_isbn_lock_connection_failure_exits_1(cli, monkeypatch, capsys):
    """#216: the NDL lock connection fails to open (say the tunnel dropped
    between the two connects): exit 1, the data connection closed, no request."""
    import requests

    closed = []

    class Conn(_FakeConn):
        def close(self):
            closed.append(True)

    def refuse(dsn):
        raise psycopg.OperationalError("connection refused")

    class NoSession:
        def get(self, *a, **k):
            pytest.fail("an NDL request was sent")

    monkeypatch.setenv("LOAD_DSN", "postgresql://u@127.0.0.1:15432/postgres")
    monkeypatch.setattr(cli.db, "connect", lambda dsn: Conn())
    monkeypatch.setattr(cli.locks, "connect", refuse)
    monkeypatch.setattr(requests, "Session", NoSession)
    assert cli.main(["isbn"]) == 1
    assert closed == [True]
    assert "cannot connect to the database at" in capsys.readouterr().err

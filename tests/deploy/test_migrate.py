"""The migration runner (spec platform/deployment, "Migrations applied once,
in order"). It writes the Supabase CLI's history table, so `supabase db push`
sees the same state."""

from pathlib import Path

import migrate
import psycopg
import pytest

from tests.deploy.conftest import REPO, needs_docker

pytestmark = needs_docker


def write(directory: Path, files: dict[str, str]) -> Path:
    directory.mkdir(exist_ok=True)
    for name, text in files.items():
        (directory / name).write_text(text)
    return directory


def recorded(dsn: str) -> list[tuple[str, str]]:
    with psycopg.connect(dsn) as conn:
        return conn.execute(
            "SELECT version, name FROM supabase_migrations.schema_migrations "
            "ORDER BY version"
        ).fetchall()


def exists(dsn: str, table: str) -> bool:
    with psycopg.connect(dsn) as conn:
        return conn.execute("SELECT to_regclass(%s) IS NOT NULL", [table]).fetchone()[0]


def test_only_new_migrations_run(pg_dsn, tmp_path, capsys):
    d = write(
        tmp_path / "m",
        {
            "001_a.sql": "CREATE TABLE a (id int);",
            "002_b.sql": "CREATE TABLE b (id int);",
        },
    )
    assert migrate.main(["--dsn", pg_dsn, "--dir", str(d)]) == 0
    write(d, {"003_c.sql": "CREATE TABLE c (id int);"})
    capsys.readouterr()
    assert migrate.main(["--dsn", pg_dsn, "--dir", str(d)]) == 0
    printed = capsys.readouterr().out
    assert "applied 003_c.sql" in printed
    assert "001_a.sql" not in printed and "002_b.sql" not in printed
    assert recorded(pg_dsn) == [("001", "a"), ("002", "b"), ("003", "c")]


def test_failing_migration_stops_run(pg_dsn, tmp_path, capsys):
    d = write(
        tmp_path / "m",
        {
            "001_ok.sql": "CREATE TABLE ok1 (id int);",
            "002_bad.sql": "SELEC 1;",
            "003_ok.sql": "CREATE TABLE ok3 (id int);",
        },
    )
    assert migrate.main(["--dsn", pg_dsn, "--dir", str(d)]) == 1
    assert "FAILED 002_bad.sql" in capsys.readouterr().out
    assert recorded(pg_dsn) == [("001", "ok")]
    assert not exists(pg_dsn, "ok3")


def test_history_table_matches_cli(pg_dsn, tmp_path):
    d = write(tmp_path / "m", {"001_a.sql": "SELECT 1;"})
    assert migrate.main(["--dsn", pg_dsn, "--dir", str(d)]) == 0
    with psycopg.connect(pg_dsn) as conn:
        columns = conn.execute(
            """
            SELECT a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull
            FROM pg_attribute AS a
            WHERE a.attrelid = 'supabase_migrations.schema_migrations'::regclass
              AND a.attnum > 0 AND NOT a.attisdropped
            ORDER BY a.attname
            """
        ).fetchall()
        pkey = conn.execute(
            """
            SELECT a.attname FROM pg_index AS i
            JOIN pg_attribute AS a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
            WHERE i.indrelid = 'supabase_migrations.schema_migrations'::regclass
              AND i.indisprimary
            """
        ).fetchall()
    assert columns == [
        ("name", "text", False),
        ("statements", "text[]", False),
        ("version", "text", True),
    ]
    assert pkey == [("version",)]


def test_rerun_is_noop(pg_dsn, tmp_path, capsys):
    d = write(tmp_path / "m", {"001_a.sql": "CREATE TABLE a (id int);"})
    assert migrate.main(["--dsn", pg_dsn, "--dir", str(d)]) == 0
    capsys.readouterr()
    assert migrate.main(["--dsn", pg_dsn, "--dir", str(d)]) == 0
    assert "applied" not in capsys.readouterr().out
    assert recorded(pg_dsn) == [("001", "a")]


def test_statements_hold_file_text(pg_dsn, tmp_path):
    text = "CREATE TABLE a (id int);\n-- 100% sure\n"
    d = write(tmp_path / "m", {"001_a.sql": text})
    assert migrate.main(["--dsn", pg_dsn, "--dir", str(d)]) == 0
    with psycopg.connect(pg_dsn) as conn:
        statements = conn.execute(
            "SELECT statements FROM supabase_migrations.schema_migrations"
        ).fetchone()[0]
    assert statements == [text]


def test_skips_unmatched_files(pg_dsn, tmp_path):
    d = write(
        tmp_path / "m",
        {
            "README.md": "not sql",
            "x_nodigits.sql": "CREATE TABLE stray (id int);",
            "001_a.sql": "CREATE TABLE a (id int);",
        },
    )
    assert migrate.main(["--dsn", pg_dsn, "--dir", str(d)]) == 0
    assert recorded(pg_dsn) == [("001", "a")]
    assert not exists(pg_dsn, "stray")


def test_order_ignores_listing(pg_dsn, tmp_path, monkeypatch):
    d = write(
        tmp_path / "m",
        {
            "001_a.sql": "CREATE TABLE a (id int PRIMARY KEY);",
            "002_b.sql": "CREATE TABLE b (a_id int REFERENCES a (id));",
        },
    )
    real_iterdir = Path.iterdir
    monkeypatch.setattr(
        Path, "iterdir", lambda self: iter(sorted(real_iterdir(self), reverse=True))
    )
    assert migrate.main(["--dsn", pg_dsn, "--dir", str(d)]) == 0
    assert recorded(pg_dsn) == [("001", "a"), ("002", "b")]


def test_real_migrations_apply(pg_dsn):
    migrations = REPO / "supabase" / "migrations"
    assert migrate.main(["--dsn", pg_dsn, "--dir", str(migrations)]) == 0
    assert len(recorded(pg_dsn)) == len(list(migrations.glob("*.sql")))


@pytest.mark.parametrize("argv", [[], ["--dir", "x"]])
def test_dsn_required(argv, monkeypatch, capsys):
    monkeypatch.delenv("MIGRATE_DSN", raising=False)
    with pytest.raises(SystemExit):
        migrate.main(argv)

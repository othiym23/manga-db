"""Behaviour tests for the db:test / db:dump mise tasks (need Docker)."""

import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MIGRATIONS = REPO / "supabase" / "migrations"
TESTS = REPO / "supabase" / "tests"
FOUNDATION = MIGRATIONS / "20261206000000_foundation.sql"
HARNESS = TESTS / "000_harness.test.sql"


def _docker_available():
    try:
        return (
            subprocess.run(
                ["docker", "info"], capture_output=True, check=False
            ).returncode
            == 0
        )
    except FileNotFoundError:
        return False


pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(not _docker_available(), reason="Docker is not available"),
]


# Labels the containers this process starts, so a run's leftover check ignores
# other runs' containers on the same machine (issue #84).
RUN_ID = uuid.uuid4().hex


def db_test(*args):
    return subprocess.run(
        ["mise", "run", "db:test", *args],
        cwd=REPO,
        env={**os.environ, "MANGA_DB_TEST_RUN": RUN_ID},
        capture_output=True,
        text=True,
        check=False,
    )


def leftover_containers():
    out = subprocess.run(
        [
            "docker",
            "ps",
            "-a",
            "-q",
            "--filter",
            f"label=manga-db-test-run={RUN_ID}",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout.split()


def dirs(tmp_path, migration_sql=None, test_sql=None):
    """Temp migrations and tests dirs holding only the given SQL."""
    mig = tmp_path / "migrations"
    tst = tmp_path / "tests"
    mig.mkdir()
    tst.mkdir()
    if migration_sql is not None:
        (mig / "20261206000001_case.sql").write_text(migration_sql)
    if test_sql is not None:
        (tst / "001_case.test.sql").write_text(test_sql)
    return mig, tst


def tap(body, plan=1, finish=True):
    """A minimal pgTAP file following the project conventions."""
    return (
        "BEGIN;\nCREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;\n"
        f"SET search_path = public, extensions;\nSELECT plan({plan});\n{body}\n"
        + ("SELECT * FROM finish(true);\n" if finish else "")
        + "ROLLBACK;\n"
    )


PASSING = tap("SELECT ok(true, 'fine');")


def out(done):
    return done.stdout + done.stderr


def test_load_error_fails(tmp_path):
    # Scenario: Schema load error fails the run
    mig, tst = dirs(tmp_path, "SELECT * FROM missing_table;\n", PASSING)
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode != 0
    assert "missing_table" in out(done)


def test_failing_assertion_fails(tmp_path):
    # Scenario: Failing assertion fails the run
    mig, tst = dirs(
        tmp_path,
        "SELECT 1;\n",
        tap("SELECT ok(false, 'boom');"),
    )
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode != 0
    assert "boom" in out(done)


def test_container_carries_run_label():
    # Issue #84: the container is labelled so a run can find only its own
    script = (
        f'source "{REPO}/scripts/db/lib.sh"; start_container || exit 1; '
        "docker inspect -f '{{index .Config.Labels \"manga-db-test-run\"}}' "
        '"$CONTAINER"'
    )
    done = subprocess.run(
        ["bash", "-c", script],
        env={**os.environ, "MANGA_DB_TEST_RUN": "label-check"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip().splitlines()[-1] == "label-check"


def test_container_removed(tmp_path):
    # Scenario: Container is removed
    mig, tst = dirs(tmp_path, "SELECT 1;\n", PASSING)
    assert db_test("--migrations", str(mig), "--tests", str(tst)).returncode == 0
    assert leftover_containers() == []
    mig2 = tmp_path / "bad"
    mig2.mkdir()
    (mig2 / "20261206000001_bad.sql").write_text("SELECT * FROM missing_table;\n")
    assert db_test("--migrations", str(mig2), "--tests", str(tst)).returncode != 0
    assert leftover_containers() == []


def test_reversed_order_same_result(tmp_path):
    # Scenario: Reversed order
    mig, tst = dirs(tmp_path, "SELECT 1;\n")
    (tst / "001_a.test.sql").write_text(PASSING)
    (tst / "002_b.test.sql").write_text(PASSING)
    fwd = db_test("--migrations", str(mig), "--tests", str(tst))
    rev = db_test("--migrations", str(mig), "--tests", str(tst), "--reverse")
    assert fwd.returncode == 0 and rev.returncode == 0
    assert fwd.stdout.index("001_a.test.sql") < fwd.stdout.index("002_b.test.sql")
    assert rev.stdout.index("002_b.test.sql") < rev.stdout.index("001_a.test.sql")
    # The real suite passes both ways.
    assert db_test().returncode == 0
    assert db_test("--reverse").returncode == 0


def run_with_test_file(tmp_path, sql):
    mig, tst = dirs(tmp_path, "SELECT 1;\n", sql)
    return db_test("--migrations", str(mig), "--tests", str(tst))


def test_missing_tests_dir_fails(tmp_path):
    mig, _ = dirs(tmp_path, "SELECT 1;\n")
    done = db_test("--migrations", str(mig), "--tests", str(tmp_path / "typo"))
    assert done.returncode != 0
    assert "not found" in out(done)


def test_empty_tests_dir_fails(tmp_path):
    mig, tst = dirs(tmp_path, "SELECT 1;\n")
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode != 0
    assert "no test files" in out(done)


def test_missing_or_empty_migrations_dir_fails(tmp_path):
    _, tst = dirs(tmp_path, None, PASSING)
    done = db_test("--migrations", str(tmp_path / "typo"), "--tests", str(tst))
    assert done.returncode != 0
    done = db_test("--migrations", str(tmp_path / "migrations"), "--tests", str(tst))
    assert done.returncode != 0
    assert "no migrations" in out(done)


def test_plan_mismatch_fails(tmp_path):
    done = run_with_test_file(tmp_path, tap("SELECT ok(true, 'only one');", plan=2))
    assert done.returncode != 0
    assert "001_case.test.sql" in done.stderr


def test_missing_finish_still_fails_on_not_ok(tmp_path):
    done = run_with_test_file(tmp_path, tap("SELECT ok(false, 'quiet');", finish=False))
    assert done.returncode != 0
    assert "001_case.test.sql" in done.stderr


def test_no_plan_fails(tmp_path):
    sql = (
        "BEGIN;\nCREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;\n"
        "SET search_path = public, extensions;\nSELECT ok(true, 'x');\nROLLBACK;\n"
    )
    done = run_with_test_file(tmp_path, sql)
    assert done.returncode != 0
    assert "001_case.test.sql" in done.stderr


def test_file_without_transaction_fails(tmp_path):
    sql = "SET search_path = public, extensions;\nSELECT plan(1);\nSELECT ok(true);\n"
    done = run_with_test_file(tmp_path, sql)
    assert done.returncode != 0
    assert "BEGIN;" in done.stderr


def test_autocommitting_test_cannot_change_snapshot(tmp_path):
    # The dump is taken before any test file runs.
    mig, tst = dirs(tmp_path, "CREATE TABLE t (id integer PRIMARY KEY);\n")
    snap = tmp_path / "snap.sql"
    subprocess.run(
        ["scripts/db/dump.sh", "--migrations", str(mig), "--out", str(snap)],
        cwd=REPO,
        check=True,
        capture_output=True,
    )
    (tst / "001_leak.test.sql").write_text(
        tap("COMMIT; CREATE TABLE leaked (id integer); SELECT ok(true);").replace(
            "ROLLBACK;", "BEGIN;\nROLLBACK;"
        )
    )
    done = db_test(
        "--migrations", str(mig), "--tests", str(tst), "--snapshot", str(snap)
    )
    assert "manga.sql is stale" not in out(done)


def test_stale_snapshot_fails(tmp_path):
    # Scenario: Stale snapshot fails the run
    stale = tmp_path / "manga.sql"
    shutil.copy(REPO / "manga.sql", stale)
    with stale.open("a") as fh:
        fh.write("-- one extra line\n")
    done = db_test("--snapshot", str(stale))
    assert done.returncode != 0
    assert "manga.sql is stale" in out(done)


def test_cascade_fk_fails(tmp_path):
    # Scenario: Foreign key without RESTRICT fails the run
    mig, tst = dirs(
        tmp_path,
        "CREATE TABLE parent (id integer PRIMARY KEY);\n"
        "CREATE TABLE child (\n"
        "    id integer PRIMARY KEY,\n"
        "    parent_id integer NOT NULL,\n"
        "    CONSTRAINT child_parent_fk FOREIGN KEY (parent_id)\n"
        "        REFERENCES parent (id) ON DELETE CASCADE\n"
        ");\n",
    )
    shutil.copy(FOUNDATION, mig / FOUNDATION.name)
    shutil.copy(HARNESS, tst / HARNESS.name)
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode != 0
    assert "child_parent_fk" in out(done)


RENAME = "20261206001000_source_glossary_identifiers.sql"
# Rows in the shape before the rename (old names and values).
PRE_RENAME_ROWS = """
INSERT INTO 著作 (id, title, 連載状況, 典拠形アクセス・ポイント)
VALUES (1, '完結した作品', '完結', '完結した作品');
INSERT INTO 個人 (id, 名前, 名前カナ, namae_romaji, 典拠形アクセス・ポイント)
VALUES (1, '藤田', 'フジタ', 'Fujita', '藤田');
INSERT INTO 出版社 (id, native_name, english_name) VALUES (1, '一迅社', 'Ichijinsha');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (1, 1, 'ja', true, '完結した作品. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (1, 'tankoubon');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(1, 1, 'tankoubon', '1'), (2, 1, 'tankoubon', '1特典');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示) VALUES
(1, 1, '冊子', 1, '通常版'), (2, 2, '冊子', 1, 'アニメイト特典');
INSERT INTO 付録 (体現形_id, accompanies_体現形_id) VALUES (2, 1);
"""


def test_rename_migration_preserves_rows(tmp_path):
    # Review Focus 1: rows that exist when the rename runs keep their meaning.
    mig, tst = dirs(tmp_path)
    for f in sorted(MIGRATIONS.glob("*.sql")):
        if f.name < RENAME:
            shutil.copy(f, mig / f.name)
    (mig / "20261206000999_rows.sql").write_text(PRE_RENAME_ROWS)
    shutil.copy(MIGRATIONS / RENAME, mig / RENAME)
    (tst / "001_rows.test.sql").write_text(
        tap(
            "SELECT is((SELECT serialization_status::text FROM 著作 WHERE id = 1),"
            " 'completed', 'a 完結 著作 is completed');\n"
            "SELECT is((SELECT 優先名称 || '/' || 優先名称の読み FROM 個人 WHERE id = 1),"
            " '藤田/フジタ', 'the name and reading are kept');\n"
            "SELECT results_eq('SELECT 記述対象_体現形_id, 関連先_体現形_id FROM 付属・付加',"
            " 'VALUES (1, 2)', 'the bonus is the 関連先 of the main release');",
            plan=3,
        )
    )
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode == 0, out(done)


NAMING = "20261206001100_apply_naming_rule.sql"
# Rows in the shape before the ADR-008 rename (old names and values).
PRE_NAMING_ROWS = """
INSERT INTO 著作 (id, title, serialization_status, 典拠形アクセス・ポイント)
VALUES (1, '完結した作品', 'completed', '完結した作品');
INSERT INTO 出版社 (id, native_name, english_name) VALUES (1, '一迅社', 'Ichijinsha');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (1, 1, 'ja', true, '完結した作品. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (1, 'tankoubon');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (1, 1, 'tankoubon', '1');
INSERT INTO doujinshi (id, title) VALUES (1, '合同誌');
INSERT INTO 個別資料 (id, doujinshi_id, status) VALUES (1, 1, 'pending');
INSERT INTO 小売店 (id, title) VALUES (1, '秋葉原店');
INSERT INTO 小売店_section (id, 小売店_id, floor_label, name, display_order)
VALUES (1, 1, '3F', '百合', 1);
INSERT INTO シリーズ (id, 出版社_id, name) VALUES (1, 1, '百合姫コミックス');
INSERT INTO section_シリーズ (section_id, シリーズ_id) VALUES (1, 1);
INSERT INTO vocabulary (id, name, maintainer, authority_level, role)
VALUES (100, 'test audience', 'owner', 'personal', '対象利用者');
INSERT INTO 統制語 (id, vocabulary_id, role, label) VALUES (100, 100, '対象利用者', '青年');
INSERT INTO 付与 (著作_id, 統制語_id, source, 出典, retrieved_on)
VALUES (1, 100, 'import', 'openBD', '2026-12-01');
"""


def test_naming_migration_preserves_rows(tmp_path):
    # Review Focus 3: rows that exist when the ADR-008 rename runs keep their
    # meaning.
    mig, tst = dirs(tmp_path)
    for f in sorted(MIGRATIONS.glob("*.sql")):
        if f.name < NAMING:
            shutil.copy(f, mig / f.name)
    (mig / "20261206001099_rows.sql").write_text(PRE_NAMING_ROWS)
    shutil.copy(MIGRATIONS / NAMING, mig / NAMING)
    (tst / "001_rows.test.sql").write_text(
        tap(
            "SELECT is((SELECT 連載状況::text FROM 著作 WHERE id = 1),"
            " '完結', 'a completed 著作 is 完結');\n"
            "SELECT is((SELECT edition_type::text FROM 巻 WHERE id = 1),"
            " '単行本', 'a tankoubon 巻 is 単行本');\n"
            "SELECT is((SELECT 同人誌_id FROM 個別資料 WHERE id = 1),"
            " 1, 'the doujinshi copy keeps its 同人誌');\n"
            "SELECT results_eq('SELECT 売場_id, シリーズ_id FROM 売場_シリーズ',"
            " 'VALUES (1, 1)', 'the section keeps its シリーズ');\n"
            "SELECT is((SELECT source::text FROM 付与 WHERE 著作_id = 1),"
            " '取込', 'an import 付与 is 取込');",
            plan=5,
        )
    )
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode == 0, out(done)


NAMING_GLOSSARY = """## Terms

| 用語 | 読み | Gloss | Definition | Source | Kind | Schema | Status |
| -- | -- | -- | -- | -- | -- | -- | -- |
| シリーズ | シリーズ | series | A series. | NCR2018 §2.10 | standard | | verified |
"""


def test_naming_check_fails_on_mixed_table(tmp_path):
    # The naming check lists tables, not constraints: section_シリーズ is
    # reported once, as a table, though its _pkey constraint also mixes.
    mig, tst = dirs(
        tmp_path,
        "CREATE TABLE section_シリーズ (id integer CONSTRAINT section_シリーズ_pkey PRIMARY KEY);\n",
        PASSING,
    )
    glossary = tmp_path / "glossary.md"
    glossary.write_text(NAMING_GLOSSARY)
    done = db_test(
        "--migrations", str(mig), "--tests", str(tst), "--glossary", str(glossary)
    )
    assert done.returncode != 0, out(done)
    assert "naming: table section_シリーズ: mixes English and Japanese" in out(done)
    assert out(done).count("section_シリーズ") == 1, out(done)


def test_naming_check_lists_every_kind(tmp_path):
    # Review Focus 4: the catalog query lists each kind of identifier.
    mig, tst = dirs(
        tmp_path,
        "CREATE TABLE things (id integer PRIMARY KEY, w_シリーズ integer);\n"
        "CREATE VIEW things_view AS SELECT id AS x_シリーズ FROM things;\n"
        "CREATE FUNCTION things_fn() RETURNS TABLE (y_シリーズ integer)\n"
        "LANGUAGE sql AS 'SELECT 1';\n"
        "CREATE TYPE things_kind AS ENUM ('z_シリーズ');\n"
        "CREATE DOMAIN d_シリーズ AS integer;\n"
        "CREATE FUNCTION things_arg(x_シリーズ integer) RETURNS integer\n"
        "LANGUAGE sql AS 'SELECT 1';\n"
        "CREATE FUNCTION things_mixed(a_シリーズ integer, OUT b_シリーズ integer)\n"
        "LANGUAGE sql AS 'SELECT 1';\n"
        "CREATE FUNCTION things_unnamed(integer) RETURNS integer\n"
        "LANGUAGE sql AS 'SELECT 1';\n",
        PASSING,
    )
    glossary = tmp_path / "glossary.md"
    glossary.write_text(NAMING_GLOSSARY)
    done = db_test(
        "--migrations", str(mig), "--tests", str(tst), "--glossary", str(glossary)
    )
    assert done.returncode != 0, out(done)
    for line in [
        "naming: column things.w_シリーズ: mixes English and Japanese",
        "naming: column things_view.x_シリーズ: mixes English and Japanese",
        "naming: function column things_fn.y_シリーズ: mixes English and Japanese",
        "naming: enum value things_kind.z_シリーズ: mixes English and Japanese",
        "naming: domain d_シリーズ: mixes English and Japanese",
        "naming: function argument things_arg.x_シリーズ: mixes English and Japanese",
        "naming: function argument things_mixed.a_シリーズ: mixes English and Japanese",
        "naming: function column things_mixed.b_シリーズ: mixes English and Japanese",
    ]:
        assert line in out(done), out(done)
    # Review Focus 1: each argument once.
    assert out(done).count("things_mixed.b_シリーズ") == 1, out(done)


IDENTIFIERS = REPO / "scripts" / "db" / "identifiers.sql"


def test_identifiers_skip_unnamed_arguments(tmp_path):
    # Review Focus 3: an unnamed argument, alone or beside named ones, lists
    # no `function.` line; the named argument is still listed.
    query = IDENTIFIERS.read_text().rstrip().rstrip(";")
    mig, tst = dirs(
        tmp_path,
        "CREATE FUNCTION things_unnamed(integer) RETURNS integer\n"
        "LANGUAGE sql AS 'SELECT 1';\n"
        "CREATE FUNCTION things_partly(a integer, integer) RETURNS integer\n"
        "LANGUAGE sql AS 'SELECT 1';\n",
    )
    (tst / "001_identifiers.test.sql").write_text(
        tap(
            f"SELECT is_empty($q$ SELECT * FROM ({query}\n) AS i (kind, name)"
            " WHERE name LIKE '%.' $q$, 'no unnamed argument is listed');\n"
            f'SELECT results_eq($q$ SELECT name COLLATE "default" FROM ({query}\n) AS i (kind, name)'
            " WHERE name LIKE 'things_partly.%' $q$,"
            " $q$ VALUES ('things_partly.a') $q$, 'the named argument is listed');",
            plan=2,
        )
    )
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode == 0, out(done)


def test_naming_check_passes_compliant_schema(tmp_path):
    mig, tst = dirs(
        tmp_path,
        "CREATE TABLE シリーズ (id integer PRIMARY KEY, notes text);\n",
        PASSING,
    )
    glossary = tmp_path / "glossary.md"
    glossary.write_text(NAMING_GLOSSARY)
    done = db_test(
        "--migrations", str(mig), "--tests", str(tst), "--glossary", str(glossary)
    )
    assert done.returncode == 0, out(done)


def test_anon_check_names_open_table(tmp_path):
    # Spec platform/api-access, "New table left open to anon fails the check":
    # the real migrations plus one table that grants anon something. (New
    # tables no longer get anon's default grants, since migration
    # 20261206001400 changed postgres's default privileges.) The harness must
    # name that table and nothing else.
    mig = tmp_path / "migrations"
    tst = tmp_path / "tests"
    shutil.copytree(REPO / "supabase" / "migrations", mig)
    tst.mkdir()
    shutil.copy(REPO / "supabase" / "tests" / "000_harness.test.sql", tst)
    (mig / "99999999999999_open.sql").write_text(
        "CREATE TABLE open_to_anon (id int PRIMARY KEY);\n"
        "GRANT SELECT ON open_to_anon TO anon;\n"
    )
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode != 0, out(done)
    offenders = [
        line
        for line in out(done).splitlines()
        if re.search(r'^#\s+\("(table|sequence|function) ', line)
    ]
    assert offenders, out(done)
    assert all("open_to_anon" in line for line in offenders), offenders


def test_anon_check_names_column_grant(tmp_path):
    # A column-level grant opens that column to the anon key just as surely;
    # has_table_privilege alone doesn't see it (final review, 2026-12-06).
    mig = tmp_path / "migrations"
    tst = tmp_path / "tests"
    shutil.copytree(REPO / "supabase" / "migrations", mig)
    tst.mkdir()
    shutil.copy(REPO / "supabase" / "tests" / "000_harness.test.sql", tst)
    (mig / "99999999999999_open.sql").write_text(
        "CREATE TABLE open_column (id int PRIMARY KEY, note text);\n"
        "GRANT SELECT (note) ON open_column TO anon;\n"
    )
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode != 0, out(done)
    offenders = [
        line
        for line in out(done).splitlines()
        if re.search(r'^#\s+\("(table|sequence|function) ', line)
    ]
    assert offenders, out(done)
    assert all("open_column" in line for line in offenders), offenders


def test_no_password_in_migrations():
    # Spec platform/api-access, "No password in migrations": passwords are set
    # on euterpe, never in the repository.
    # A string constant after PASSWORD: '…', E'…', U&'…' or $tag$…$tag$.
    pattern = re.compile(
        r"PASSWORD\s+(?:(?:E|U&)?'|\$\w*\$)|ENCRYPTED\s+PASSWORD", re.IGNORECASE
    )
    # Every way PostgreSQL writes a string constant, not only '…' (#113).
    for literal in ("'pw'", "E'pw'", "U&'pw'", "$$pw$$", "$pw$pw$pw$"):
        assert pattern.search(f"ALTER ROLE r PASSWORD {literal}"), literal
    assert not pattern.search("ALTER ROLE r PASSWORD NULL")
    offenders = [
        p.name
        for p in sorted(MIGRATIONS.glob("*.sql"))
        if pattern.search(p.read_text())
    ]
    assert offenders == []


def test_dump_includes_ingest(tmp_path):
    # airtable-loaders: the load ledger is in the schema snapshot.
    snap = tmp_path / "manga.sql"
    done = subprocess.run(
        ["mise", "run", "db:dump", "--", "--out", str(snap)],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, out(done)
    text = snap.read_text()
    assert "CREATE TABLE ingest.load_target" in text
    assert "CREATE TABLE ingest.load_source" in text


def test_harness_checks_ingest_keys(tmp_path):
    # airtable-loaders: the harness's natural-key check covers schema ingest.
    mig = tmp_path / "migrations"
    tst = tmp_path / "tests"
    shutil.copytree(MIGRATIONS, mig)
    tst.mkdir()
    shutil.copy(HARNESS, tst)
    (mig / "99999999999999_ingest_t.sql").write_text(
        "CREATE TABLE ingest.t (id serial PRIMARY KEY, x text);\n"
    )
    done = db_test("--migrations", str(mig), "--tests", str(tst))
    assert done.returncode != 0, out(done)
    assert "every surrogate-keyed table declares an alternate key" in out(done)
    assert "ingest.t" in out(done), out(done)

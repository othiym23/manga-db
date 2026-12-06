"""Behaviour tests for the mise tasks defined in mise.toml."""

import os
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def mise(*args, cwd=REPO, env=None):
    return subprocess.run(
        ["mise", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_task_list():
    # Scenario: Task list
    out = mise("tasks", "ls").stdout
    for name in ("format", "check", "db:test", "anki"):
        lines = [ln for ln in out.splitlines() if ln.split()[:1] == [name]]
        assert lines, f"task {name} missing from:\n{out}"
        assert lines[0].split(maxsplit=1)[1:], f"task {name} has no description"


def test_format_rewraps_long_lines(tmp_path):
    # Scenario: Reformatting a document
    doc = tmp_path / "long.md"
    doc.write_text("# Title\n\n" + " ".join(["word"] * 40) + "\n")
    done = mise("run", "format", "--", str(doc))
    assert done.returncode == 0, done.stderr
    assert max(len(ln) for ln in doc.read_text().splitlines()) <= 80
    assert mise("run", "check:md-format", "--", str(doc)).returncode == 0


def test_lint_failure_names_file_and_rule(tmp_path):
    # Scenario: Lint failure fails the check
    doc = tmp_path / "skips.md"
    doc.write_text("# A\n\n### B\n")
    done = mise("run", "check:md-lint", "--", str(doc))
    assert done.returncode != 0
    assert "skips.md" in done.stdout + done.stderr
    assert "MD001" in done.stdout + done.stderr


def test_sql_lint_reads_japanese_names(tmp_path):
    # Names sqlfluff's own postgres dialect cannot lex or parse: a non-ASCII
    # type name, the katakana middle dot, a non-ASCII function name.
    sql = tmp_path / "names.sql"
    sql.write_text(
        "CREATE TYPE 付与_source AS ENUM ('owner');\n\n"
        "ALTER TABLE 個人\nADD COLUMN 典拠形アクセス・ポイント text NOT NULL;\n\n"
        "SELECT normalize_体現形_isbn(個人.優先名称) FROM 個人;\n",
        encoding="utf-8",
    )
    done = mise("run", "check:sql", "--", str(sql))
    assert done.returncode == 0, done.stdout + done.stderr


def test_sql_lint_accepts_middle_dot_rename_targets(tmp_path):
    # Issue #32: a ・ in the target of RENAME CONSTRAINT / INDEX / TRIGGER.
    sql = tmp_path / "rename.sql"
    sql.write_text(
        "ALTER TABLE 付属・付加 RENAME CONSTRAINT 付録_pkey TO 付属・付加_pkey;\n\n"
        "ALTER INDEX 付録_idx RENAME TO 付属・付加_idx;\n\n"
        "ALTER TRIGGER set_付録_modified_at ON 付属・付加\n"
        "RENAME TO set_付属・付加_modified_at;\n",
        encoding="utf-8",
    )
    done = mise("run", "check:sql", "--", str(sql))
    assert "PRS" not in done.stdout + done.stderr
    assert done.returncode == 0, done.stdout + done.stderr


def test_sql_lint_failure_names_file_and_rule(tmp_path):
    sql = tmp_path / "lower.sql"
    sql.write_text("select 1;\n")
    done = mise("run", "check:sql", "--", str(sql))
    assert done.returncode != 0
    assert "lower.sql" in done.stdout + done.stderr
    assert "CP01" in done.stdout + done.stderr


def test_sql_lint_fails_on_unparsable_sql(tmp_path):
    # A statement sqlfluff cannot parse must fail the check, so no ignore
    # setting can let a file pass without being linted.
    sql = tmp_path / "broken.sql"
    sql.write_text("CREATE TABLLE t (x integer);\n")
    done = mise("run", "check:sql", "--", str(sql))
    assert done.returncode != 0
    assert "broken.sql" in done.stdout + done.stderr
    assert "PRS" in done.stdout + done.stderr


def test_invalid_spec_fails(tmp_path):
    # Scenario: Invalid spec fails the check
    (tmp_path / "openspec").mkdir()
    shutil.copy(REPO / "openspec/config.yaml", tmp_path / "openspec/config.yaml")
    spec = tmp_path / "openspec/changes/bad/specs/x/spec.md"
    spec.parent.mkdir(parents=True)
    (tmp_path / "openspec/changes/bad/proposal.md").write_text(
        "## Why\n\nWhy this change exists, long enough to pass validation here.\n\n"
        "## What Changes\n\n- Adds x\n"
    )
    spec.write_text(
        "## ADDED Requirements\n\n### Requirement: No scenario\n\n"
        "The system SHALL do x.\n"
    )
    shutil.copy(REPO / "mise.toml", tmp_path / "mise.toml")
    # Trust the temp project through the environment, not the user's global
    # mise trust state.
    env = {**os.environ, "MISE_TRUSTED_CONFIG_PATHS": str(tmp_path)}
    done = mise("run", "check:specs", cwd=tmp_path, env=env)
    assert done.returncode != 0
    assert "scenario" in (done.stdout + done.stderr).lower()


def test_clean_repo_passes():
    # Scenario: Clean repository passes
    done = mise("run", "check")
    assert done.returncode == 0, done.stdout + done.stderr

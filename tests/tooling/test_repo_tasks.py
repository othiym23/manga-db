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
    out = mise("tasks", "ls").stdout
    for name in ("format", "check", "db:test", "anki"):
        lines = [ln for ln in out.splitlines() if ln.split()[:1] == [name]]
        assert lines, f"task {name} missing from:\n{out}"
        assert lines[0].split(maxsplit=1)[1:], f"task {name} has no description"


def test_format_rewraps_long_lines(tmp_path):
    doc = tmp_path / "long.md"
    doc.write_text("# Title\n\n" + " ".join(["word"] * 40) + "\n")
    done = mise("run", "format", "--", str(doc))
    assert done.returncode == 0, done.stderr
    assert max(len(ln) for ln in doc.read_text().splitlines()) <= 80
    assert mise("run", "check:md-format", "--", str(doc)).returncode == 0


def test_lint_failure_names_file_and_rule(tmp_path):
    doc = tmp_path / "skips.md"
    doc.write_text("# A\n\n### B\n")
    done = mise("run", "check:md-lint", "--", str(doc))
    assert done.returncode != 0
    assert "skips.md" in done.stdout + done.stderr
    assert "MD001" in done.stdout + done.stderr


def test_invalid_spec_fails(tmp_path):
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
    done = mise("run", "check")
    assert done.returncode == 0, done.stdout + done.stderr

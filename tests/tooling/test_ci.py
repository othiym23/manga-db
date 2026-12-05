"""The GitHub Actions workflow that gates pull requests and main."""

import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "ci.yml"


def load():
    assert WORKFLOW.is_file(), f"{WORKFLOW} missing"
    # PyYAML reads the bare key `on` as True.
    doc = yaml.safe_load(WORKFLOW.read_text())
    doc["on"] = doc.pop(True)
    return doc


def test_name_and_triggers():
    doc = load()
    assert doc["name"] == "ci"
    assert doc["on"] == {
        "pull_request": None,
        "push": {"branches": ["main"]},
    }


def test_one_job_named_test_on_ubuntu():
    jobs = load()["jobs"]
    assert list(jobs) == ["test"]
    assert jobs["test"]["name"] == "test"
    assert jobs["test"]["runs-on"] == "ubuntu-latest"
    assert jobs["test"]["timeout-minutes"] == 20


def test_read_only_permissions_and_cancelling_concurrency():
    doc = load()
    assert doc["permissions"] == {"contents": "read"}
    assert doc["concurrency"] == {
        "group": "ci-${{ github.ref }}",
        "cancel-in-progress": True,
    }


def test_runs_the_three_checks_in_order():
    steps = load()["jobs"]["test"]["steps"]
    runs = [s["run"] for s in steps if "run" in s]
    assert runs == ["mise run check", "uv run --locked pytest -q", "mise run db:test"]


def test_actions_are_pinned_to_commit_shas_with_versions():
    text = WORKFLOW.read_text()
    uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)(.*)$", text, re.MULTILINE)
    assert {u.split("@")[0] for u, _ in uses} == {
        "actions/checkout",
        "jdx/mise-action",
        "astral-sh/setup-uv",
    }
    for ref, comment in uses:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", ref), ref
        assert re.fullmatch(r"\s+# v\d+\.\d+\.\d+\s*", comment), comment

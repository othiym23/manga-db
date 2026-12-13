"""The triage page's static files (triage-page plan Task 2; design D2, D6)."""

import hashlib
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TRIAGE = REPO / "app" / "triage"

CREDIT = (
    "Uses the NDL Search API (国立国会図書館サーチ). Forthcoming-book data "
    "from 出版情報登録センター (JPRO)."
)


def normalise(text: str) -> str:
    return " ".join(text.split())


def test_vendored_supabase_matches_readme():
    readme = (TRIAGE / "vendor" / "README.md").read_text()
    recorded = re.search(r"\| sha256 +\| `([0-9a-f]{64})`", readme)
    assert recorded, "vendor/README.md records no sha256"
    actual = hashlib.sha256((TRIAGE / "vendor" / "supabase.js").read_bytes())
    assert actual.hexdigest() == recorded.group(1)


def test_page_has_credit_line():
    page = (TRIAGE / "index.html").read_text()
    assert CREDIT in normalise(page)


def test_config_js_ignored():
    result = subprocess.run(
        ["git", "check-ignore", "-q", "app/triage/config.js"],
        cwd=REPO,
        check=False,
    )
    assert result.returncode == 0

"""The triage page's static files (triage-page plan Task 2; design D2, D6)."""

import hashlib
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TRIAGE = REPO / "app" / "triage"

sys.path.insert(0, str(REPO / "scripts" / "deploy"))
from smoke import CREDIT  # noqa: E402  (the two copies: index.html and smoke.py)


class ElementText(HTMLParser):
    """The text inside the element with the given id."""

    def __init__(self, element_id: str):
        super().__init__()
        self.element_id = element_id
        self.depth = 0
        self.text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if self.depth or ("id", self.element_id) in attrs:
            self.depth += 1

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.text.append(data)


def normalise(text: str) -> str:
    return " ".join(text.split())


def test_vendored_supabase_matches_readme():
    readme = (TRIAGE / "vendor" / "README.md").read_text()
    recorded = re.search(r"\| sha256 +\| `([0-9a-f]{64})`", readme)
    assert recorded, "vendor/README.md records no sha256"
    actual = hashlib.sha256((TRIAGE / "vendor" / "supabase.js").read_bytes())
    assert actual.hexdigest() == recorded.group(1)


def test_page_has_credit_line():
    parser = ElementText("credit")
    parser.feed((TRIAGE / "index.html").read_text())
    assert normalise("".join(parser.text)) == CREDIT


def test_config_js_ignored():
    result = subprocess.run(
        ["git", "check-ignore", "-q", "app/triage/config.js"],
        cwd=REPO,
        check=False,
    )
    assert result.returncode == 0


def test_loader_script_is_in_the_body():
    # A dynamic import in <head> can run before the body exists (#171).
    page = (TRIAGE / "index.html").read_text()
    assert page.index("<body>") < page.index('import("./triage.js")')
    assert page.index('import("./triage.js")') > page.index('id="message"')

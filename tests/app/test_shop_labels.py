"""The string table, LABELS in app/shop/i18n.js (shared by 新刊), read in bun
(spec client/app-design: Every string has both languages; ui-audit-rules D6).
A key missing a form falls back to the key or the other language, which is
how English shows in the Japanese UI (#399)."""

import json
import shutil
import subprocess
from pathlib import Path

SHOP = Path(__file__).resolve().parents[2] / "app" / "shop"

SCRIPT = """
const { LABELS } = await import(`${process.argv[1]}/i18n.js`);
console.log(JSON.stringify(LABELS));
"""


def one_language_only(labels: dict) -> list[str]:
    """Each key without a non-empty string in both `ja` and `en`, as
    "lang:key" for the language it lacks, sorted."""
    keys = set(labels["ja"]) | set(labels["en"])
    return sorted(
        f"{lang}:{key}"
        for key in keys
        for lang in ("ja", "en")
        if not (isinstance(labels[lang].get(key), str) and labels[lang][key].strip())
    )


def test_every_key_has_both_languages():
    """Scenario: A key in one language only. The checker names a key that
    only one table holds (or holds empty); then the app's own table has
    none."""
    assert one_language_only(
        {
            "ja": {"both": "両方", "jaOnly": "日本語だけ", "blank": ""},
            "en": {"both": "Both", "blank": "Blank"},
        }
    ) == ["en:jaOnly", "ja:blank"]
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(SHOP)], capture_output=True, text=True, check=True
    )
    assert one_language_only(json.loads(result.stdout)) == []

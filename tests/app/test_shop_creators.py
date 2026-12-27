"""app/shop/creators.js's name and reading rules, run in bun (spec
client/shopping-pwa: Volume listings name their creators; change show-creators,
design D3). The line itself needs a DOM, so test_shop_stack.py covers that."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

CREATORS_JS = Path(__file__).resolve().parents[2] / "app" / "shop" / "creators.js"

# (優先名称 or 著者名, 読み) -> (name shown, reading shown)
CASES = {
    ("仲谷, 鳰", "ナカタニ, ニオ"): ("仲谷鳰", "ナカタニ ニオ"),
    ("くずしろ", "クズシロ"): ("くずしろ", None),
    ("サトウ, ナンキ", "サトウ, ナンキ"): ("サトウナンキ", None),
    ("U35", "ウミコ"): ("U35", "ウミコ"),
    ("Smith, John", "スミス, ジョン"): ("Smith, John", "スミス ジョン"),
    ("るぅ1mm", "ルゥワンmm"): ("るぅ1mm", "ルゥワンmm"),
    ("名前だけ", None): ("名前だけ", None),
}

SCRIPT = r"""
globalThis.localStorage ??= { getItem: () => null, setItem: () => {} };
const { shownName, shownReading } = await import(process.argv[1]);
const cases = JSON.parse(process.argv[2]);
console.log(JSON.stringify(cases.map(([name, reading]) =>
  [shownName(name), shownReading({ name, reading })])));
"""


@pytest.fixture(scope="module")
def shown():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(CREATORS_JS), json.dumps(list(CASES))],
        capture_output=True,
        text=True,
        check=True,
    )
    return dict(zip(CASES, map(tuple, json.loads(result.stdout)), strict=True))


@pytest.mark.parametrize("case", CASES)
def test_name_and_reading(shown, case):
    assert shown[case] == CASES[case]

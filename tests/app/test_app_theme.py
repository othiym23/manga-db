"""The two PWAs' shared palette (pwa-theme-and-icons D1, D9): the token maps,
their contrast, and that every token a file uses is one it defines."""

import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from tests.colour import contrast  # noqa: E402  (tests/app is not a package)

FILES = {
    "app/shop/shop.css": REPO / "app" / "shop" / "shop.css",
    "app/triage/triage.css": REPO / "app" / "triage" / "triage.css",
}

LIGHT = {
    "--bg": "#f6f5f2",
    "--card": "#ffffff",
    "--text": "#1d1d1f",
    "--muted": "#6b6b70",
    "--line": "#d8d6d0",
    "--error": "#b00020",
    "--primary": "#5bcefa",
    "--secondary": "#f5a9b8",
    "--on-pastel": "#1d1d1f",
    "--accent-text": "#4cadd2",
    "--accent-text-2": "#d3919e",
}
DARK = {
    "--bg": "#111113",
    "--card": "#1c1c1f",
    "--text": "#ececef",
    "--muted": "#9a9aa2",
    "--line": "#34343a",
    "--error": "#ff7b7b",
    "--primary": "#5bcefa",
    "--secondary": "#f5a9b8",
    "--on-pastel": "#1d1d1f",
    "--accent-text": "#5bcefa",
    "--accent-text-2": "#f5a9b8",
}

_HEXTOKEN = re.compile(r"(--[\w-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;")
_DARK_BLOCK = re.compile(
    r"@media \(prefers-color-scheme: dark\) \{\s*:root \{(.*?)\n  \}\s*\}", re.S
)


def tokens(css: str) -> tuple[dict, dict]:
    """The colour tokens of the light `:root` block and of the dark media
    block, as `--name` -> lower-case `#rrggbb`. The dark map holds only what
    dark overrides; the fixed pastels are defined once, in the light block."""
    media = _DARK_BLOCK.search(css)
    dark_text = media.group(1) if media else ""
    light_text = css.replace(media.group(0), "") if media else css
    root = re.search(r":root \{(.*?)\n\}", light_text, re.S)
    light_text = root.group(1) if root else ""
    return (
        {k: v.lower() for k, v in _HEXTOKEN.findall(light_text)},
        {k: v.lower() for k, v in _HEXTOKEN.findall(dark_text)},
    )


def _themes(css: str) -> dict[str, dict]:
    light, dark = tokens(css)
    return {"light": light, "dark": {**light, **dark}}


@pytest.fixture(scope="module")
def parsed() -> dict[str, dict[str, dict]]:
    return {name: _themes(path.read_text()) for name, path in FILES.items()}


def test_palette(parsed):
    for name, themes in parsed.items():
        assert themes["light"] == LIGHT, name
        assert themes["dark"] == DARK, name
    shop, triage = parsed.values()
    assert shop == triage
    for name, path in FILES.items():
        assert "--accent:" not in path.read_text(), name


def test_contrast(parsed):
    assert round(contrast("#5BCEFA", "#111113"), 2) == 10.47
    for name, themes in parsed.items():
        for scheme, t in themes.items():
            for fg in ("--muted", "--error"):
                for bg in ("--bg", "--card"):
                    assert contrast(t[fg], t[bg]) >= 4.5, (name, scheme, fg, bg)
            for bg in ("--primary", "--secondary"):
                assert contrast(t["--on-pastel"], t[bg]) >= 4.5, (name, scheme, bg)
            for fg in ("--accent-text", "--accent-text-2"):
                if scheme == "dark":
                    floors = {t["--bg"]: 4.5, t["--card"]: 4.5}
                else:
                    floors = {"#ffffff": 2.5, "#f6f5f2": 2.3}
                for bg, floor in floors.items():
                    assert contrast(t[fg], bg) >= floor, (name, scheme, fg, bg)


def test_every_token_used_is_defined():
    undefined = []
    for name, path in FILES.items():
        css = path.read_text()
        # Defined in the light `:root` block, which every theme falls back to.
        root = re.search(r":root \{(.*?)\n\}", css, re.S).group(1)
        defined = set(re.findall(r"(--[\w-]+)\s*:", root))
        for used in sorted(set(re.findall(r"var\((--[\w-]+)", css)) - defined):
            undefined.append(f"{name}: {used}")
    assert not undefined

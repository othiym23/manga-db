"""The PWA's palette (pwa-theme-and-icons D1, D9): the token maps,
their contrast, and that every token a file uses is one it defines."""

import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import zlib
from html.parser import HTMLParser
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from tests.colour import contrast, style  # noqa: E402  (tests/app is not a package)

sys.path.insert(0, str(REPO / "scripts" / "app"))
sys.path.insert(0, str(REPO / "scripts" / "deploy"))
import icons  # noqa: E402
import shop_files  # noqa: E402
import stage_apps  # noqa: E402

FILES = {
    "app/shop/shop.css": REPO / "app" / "shop" / "shop.css",
    # The desk's 表紙 page keeps the shop's palette (cover-attach D1).
    "app/desk/covers/covers.css": REPO / "app" / "desk" / "covers" / "covers.css",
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
    "--fill": "#efeeea",  # the grey verdict bands (shop-scan-verdict D2)
    "--sheet": "#ffffff",  # the scan result's sheet (shop-scan-verdict D7)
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
    "--fill": "#2c2c31",
    # Lighter than the page and the cards (owner, Gate 4, 2026-12-22).
    "--sheet": "#242428",
}

# Tokens one file adds to the shared palette: 新刊's chosen row in the split
# (ipad-triage-split D2), a plain colour since color-mix() is newer than
# Safari 16.0 (D8).
EXTRA = {
    "app/shop/shop.css": {
        "light": {"--chosen": "#e3f5fd"},
        "dark": {"--chosen": "#1f3440"},
    },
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
        extra = EXTRA.get(name, {})
        assert themes["light"] == {**LIGHT, **extra.get("light", {})}, name
        assert themes["dark"] == {**DARK, **extra.get("dark", {})}, name
    for name, path in FILES.items():
        assert "--accent:" not in path.read_text(), name


def test_contrast(parsed):
    assert round(contrast("#5BCEFA", "#111113"), 2) == 10.47
    for name, themes in parsed.items():
        for scheme, t in themes.items():
            for fg in ("--muted", "--error"):
                for bg in ("--bg", "--card", "--sheet"):
                    assert contrast(t[fg], t[bg]) >= 4.5, (name, scheme, fg, bg)
            for bg in ("--primary", "--secondary"):
                assert contrast(t["--on-pastel"], t[bg]) >= 4.5, (name, scheme, bg)
            # A grey verdict band's word (shop-scan-verdict D2).
            for fg in ("--text", "--muted"):
                assert contrast(t[fg], t["--fill"]) >= 4.5, (name, scheme, fg)
                # A chosen row's title and sub-line (ipad-triage-split D2).
                if "--chosen" in t:
                    assert contrast(t[fg], t["--chosen"]) >= 4.5, (name, scheme, fg)
            for fg in ("--accent-text", "--accent-text-2"):
                if scheme == "dark":
                    floors = {t["--bg"]: 4.5, t["--card"]: 4.5, t["--sheet"]: 4.5}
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


def _png(width: int, height: int, colour_type: int = 2) -> bytes:
    """A valid PNG of one flat colour (colour type 2 is RGB, 6 is RGBA)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    pixel = b"\x11" * (4 if colour_type == 6 else 3)
    rows = b"".join(b"\x00" + pixel * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def test_source_checks(tmp_path):
    """A source must be square and at least 1024 px; alpha is noticed (D7)."""
    cases = {
        "wide.png": (_png(1024, 1000), "1024×1000"),
        "small.png": (_png(512, 512), "512×512"),
    }
    for name, (data, size) in cases.items():
        (tmp_path / name).write_bytes(data)
        problem = icons.source_problem(tmp_path / name)
        assert problem is not None and name in problem and size in problem
    ok = tmp_path / "ok.png"
    ok.write_bytes(_png(1024, 1024))
    assert icons.source_problem(ok) is None
    assert not icons.has_alpha(ok)
    rgba = tmp_path / "rgba.png"
    rgba.write_bytes(_png(1024, 1024, 6))
    assert icons.has_alpha(rgba)
    junk = tmp_path / "junk.png"
    junk.write_bytes(b"not a png")
    with pytest.raises(ValueError, match="junk.png"):
        icons.png_info(junk)
    problem = icons.source_problem(junk)
    assert problem is not None and "junk.png" in problem and "not a PNG" in problem


def test_sources_recorded(tmp_path):
    """sources.json matches the committed sources; a changed byte is named."""
    assert icons.source_problems(REPO / "app" / "icon-sources") == []
    copy = tmp_path / "icon-sources"
    shutil.copytree(REPO / "app" / "icon-sources", copy)
    data = bytearray((copy / "shop.png").read_bytes())
    data[-20] ^= 1
    (copy / "shop.png").write_bytes(bytes(data))
    problems = icons.source_problems(copy)
    assert len(problems) == 1 and "shop.png" in problems[0]
    assert problems[0].endswith("run mise run icons")


APPS = {"shop": "漫画女神"}


class _Head(HTMLParser):
    def __init__(self):
        super().__init__()
        self.metas: list[dict] = []
        self.links: list[dict] = []

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            self.metas.append(dict(attrs))
        elif tag == "link":
            self.links.append(dict(attrs))


def _head(app: str) -> _Head:
    parser = _Head()
    parser.feed((REPO / "app" / app / "index.html").read_text())
    return parser


@pytest.mark.parametrize("app", APPS)
def test_head(app):
    head = _head(app)
    root = REPO / "app" / app
    named = {m["name"]: m for m in head.metas if "name" in m and "media" not in m}
    themes = {
        (m.get("media"), m["content"])
        for m in head.metas
        if m.get("name") == "theme-color"
    }
    assert themes == {
        ("(prefers-color-scheme: light)", "#f6f5f2"),
        ("(prefers-color-scheme: dark)", "#111113"),
    }
    assert named["color-scheme"]["content"] == "light dark"
    assert named["apple-mobile-web-app-capable"]["content"] == "yes"
    assert named["apple-mobile-web-app-title"]["content"] == APPS[app]
    links = {link["rel"]: link for link in head.links}
    assert links["manifest"]["href"] == "manifest.json"
    touch = links["apple-touch-icon"]["href"]
    assert icons.png_info(root / touch)[:2] == (180, 180)
    assert links["icon"]["href"] == "icon-192.png"
    assert links["icon"]["sizes"] == "192x192"


@pytest.mark.parametrize("app", APPS)
def test_manifest_icons(app):
    root = REPO / "app" / app
    manifest = json.loads((root / "manifest.json").read_text())
    assert {(i["sizes"], i.get("purpose", "any")) for i in manifest["icons"]} == {
        ("192x192", "any"),
        ("512x512", "any"),
        ("512x512", "maskable"),
    }
    for icon in manifest["icons"]:
        side = int(icon["sizes"].split("x")[0])
        assert icon["type"] == "image/png"
        assert icons.png_info(root / icon["src"])[:2] == (side, side)
    assert manifest["background_color"] == manifest["theme_color"] == "#111113"


def test_sources_not_shipped():
    banned = {
        hashlib.sha256((REPO / "app/icon-sources" / name).read_bytes()).hexdigest()
        for name in ("shop.png",)
    }
    for app in (*APPS, "triage"):
        for path in (REPO / "app" / app).rglob("*"):
            if path.is_file():
                assert hashlib.sha256(path.read_bytes()).hexdigest() not in banned, path


def test_style_asks_again_for_a_replaced_element():
    """A list rebuilt between matching and reading leaves a detached node,
    whose colours compute as "": style() asks again (seen in CI on #322)."""
    answers = [None, None, {"color": "rgb(0, 0, 0)"}]

    class Locator:
        def evaluate(self, _script):
            return answers.pop(0)

    assert style(Locator()) == {"color": "rgb(0, 0, 0)"}


CALLS = []


def _fake_make(src, out_dir):
    """Stands in for icons.make_icons (sips is macOS only): flat PNGs at the
    declared sizes, none byte-equal to the source. Records each call."""
    CALLS.append((src, out_dir))
    assert src.is_file(), src
    for name, size in (
        ("icon-180.png", 180),
        ("icon-192.png", 192),
        ("icon-512.png", 512),
        ("icon-maskable-512.png", 512),
    ):
        (out_dir / name).write_bytes(_png(size, size, 6))


def _tracked(app):
    done = subprocess.run(
        ["git", "ls-files", f"app/{app}"], cwd=REPO, capture_output=True, text=True
    )
    return sorted(line.removeprefix(f"app/{app}/") for line in done.stdout.split())


def _files(root):
    return sorted(
        p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()
    )


def test_stage_placeholders(tmp_path):
    """No owner's source: each staged app is the committed app, byte for byte,
    and nothing else (private-app-icons D4.1); the moved page at triage/ is
    its index.html alone (unified-app D7)."""
    (tmp_path / "src").mkdir()
    out = tmp_path / "stage"
    stage_apps.stage(REPO / "app", out, tmp_path / "src", make=_fake_make)
    assert _files(out / "triage") == ["index.html"]
    assert (out / "triage/index.html").read_bytes() == (
        REPO / "app/triage/index.html"
    ).read_bytes()
    # the desk, served at /desk/ (cover-attach D1): copied as committed
    assert _files(out / "desk") == _files(REPO / "app/desk")
    assert "covers/index.html" in _files(out / "desk")
    for app in APPS:
        assert _files(out / app) == _tracked(app)
        for name in _tracked(app):
            committed = (REPO / "app" / app / name).read_bytes()
            assert (out / app / name).read_bytes() == committed
            # copy2: unchanged files keep their mtime, so rsync skips them
            assert (out / app / name).stat().st_mtime_ns == (
                REPO / "app" / app / name
            ).stat().st_mtime_ns


def test_stage_owners_icons(tmp_path, monkeypatch):
    """An owner's source: its icons replace the placeholders under the same
    names, the rest is untouched, the shop's VERSION follows, a bad source
    stops the stage (D2, D3, D4.2, D4.4). The owner's triage.png is neither
    used nor checked: the moved page has no icons (unified-app D7)."""
    src = tmp_path / "owner"
    src.mkdir()
    monkeypatch.setenv("MANGA_ICON_SOURCES", str(src))
    assert icons.private_sources() == src
    source = _png(1024, 1024)
    for app in (*APPS, "triage"):
        (src / f"{app}.png").write_bytes(source)
    source_sha = hashlib.sha256(source).hexdigest()
    out = tmp_path / "stage"
    CALLS.clear()
    stage_apps.stage(REPO / "app", out, src, make=_fake_make)
    assert CALLS == [(src / "shop.png", out / "shop")]
    assert _files(out / "triage") == ["index.html"]
    for app in APPS:
        names = _tracked(app)
        assert _files(out / app) == names
        for name in names:
            staged = out / app / name
            assert hashlib.sha256(staged.read_bytes()).hexdigest() != source_sha
            if name.startswith("icon-"):
                side = 512 if "512" in name else int(name[5:8])
                assert icons.png_info(staged)[:2] == (side, side)
            elif name != "sw.js":
                assert staged.read_bytes() == (REPO / "app" / app / name).read_bytes()
    shop = out / "shop"
    assert shop_files.precache_problems(shop) == []
    version = shop_files.content_version(shop)
    assert f'const VERSION = "{version}";' in (shop / "sw.js").read_text()
    assert version != shop_files.content_version(REPO / "app" / "shop")
    # a bad triage.png is neither checked nor used
    (src / "triage.png").write_bytes(_png(512, 512))
    stage_apps.stage(REPO / "app", tmp_path / "stage2", src, make=_fake_make)
    assert _files(tmp_path / "stage2/triage") == ["index.html"]
    # a bad shop.png stops the stage before it is touched
    (src / "shop.png").write_bytes(_png(512, 512))
    with pytest.raises(SystemExit, match="shop.png"):
        stage_apps.stage(REPO / "app", tmp_path / "stage3", src, make=_fake_make)
    assert not (tmp_path / "stage3").exists()


def test_stage_amazon_mark(tmp_path):
    """The owner's amazon-mark.png replaces the placeholder as is, VERSION
    follows, a non-PNG stops the stage; without one the placeholder stays
    (pwa-amazon-covers)."""
    src = tmp_path / "owner"
    src.mkdir()
    mark = _png(32, 32, 6)
    (src / "amazon-mark.png").write_bytes(mark)
    out = tmp_path / "stage"
    stage_apps.stage(REPO / "app", out, src, make=_fake_make)
    assert (out / "shop" / "amazon-mark.png").read_bytes() == mark
    assert (REPO / "app/shop/amazon-mark.png").read_bytes() != mark
    assert not (out / "triage" / "amazon-mark.png").exists()
    shop = out / "shop"
    assert shop_files.precache_problems(shop) == []
    assert f'"{shop_files.content_version(shop)}"' in (shop / "sw.js").read_text()
    # no mark: the placeholder is staged unchanged
    bare = tmp_path / "bare"
    bare.mkdir()
    stage_apps.stage(REPO / "app", tmp_path / "stage2", bare, make=_fake_make)
    assert (tmp_path / "stage2/shop/amazon-mark.png").read_bytes() == (
        REPO / "app/shop/amazon-mark.png"
    ).read_bytes()
    (src / "amazon-mark.png").write_bytes(b"GIF89a")
    with pytest.raises(SystemExit, match="amazon-mark.png: not a PNG"):
        stage_apps.stage(REPO / "app", tmp_path / "stage3", src, make=_fake_make)
    assert not (tmp_path / "stage3").exists()


def test_stage_never_tracked(monkeypatch):
    """The default stage lies outside the repository and holds no tracked file
    (D4.3, D5, review I1)."""
    monkeypatch.delenv("MANGA_APP_STAGE", raising=False)
    target = stage_apps.app_stage()
    assert not target.resolve().is_relative_to(REPO)
    tracked = subprocess.run(
        ["git", "ls-files", str(target)], cwd=REPO, capture_output=True, text=True
    )
    assert tracked.stdout == ""
    monkeypatch.setenv("MANGA_APP_STAGE", str(REPO / "inside"))
    assert stage_apps.main() == 2

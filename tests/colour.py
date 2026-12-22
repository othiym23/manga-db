"""Colour helpers for the theme tests (pwa-theme-and-icons D9): WCAG contrast
and the computed style of a Playwright locator, shared by the unit test and
the stack tests."""

import re
import time

SCHEMES = ("light", "dark")
STYLE_TRIES = 50

# D1's surface and text values per scheme, for the stack tests' wiring checks.
THEME = {
    "light": {
        "bg": "#f6f5f2",
        "card": "#ffffff",
        "text": "#1d1d1f",
        "muted": "#6b6b70",
        "accent-text": "#4CADD2",
        "error": "#b00020",
    },
    "dark": {
        "bg": "#111113",
        "card": "#1c1c1f",
        "text": "#ececef",
        "muted": "#9a9aa2",
        "accent-text": "#5BCEFA",
        "error": "#ff7b7b",
    },
}
PRIMARY = "#5BCEFA"
SECONDARY = "#F5A9B8"
ON_PASTEL = "#1d1d1f"

_HEX = re.compile(r"#([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})")
_RGB = re.compile(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+)\s*)?\)")


def rgb(value: str) -> tuple[int, int, int]:
    """`#rrggbb`, `rgb(r, g, b)` or `rgba(r, g, b, 1)` as (r, g, b)."""
    text = value.strip()
    if m := _HEX.fullmatch(text):
        return tuple(int(part, 16) for part in m.groups())
    if (m := _RGB.fullmatch(text)) and text.startswith(("rgb(", "rgba(")):
        alpha = m.group(4)
        has_alpha = text.startswith("rgba(")
        if has_alpha != (alpha is not None) or (has_alpha and float(alpha) != 1):
            raise ValueError(f"not an opaque colour: {value!r}")
        channels = tuple(int(part) for part in m.groups()[:3])
        if max(channels) > 255:
            raise ValueError(f"channel out of range: {value!r}")
        return channels
    raise ValueError(f"not a colour: {value!r}")


def _luminance(value: str) -> float:
    def linear(channel: int) -> float:
        c = channel / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(c) for c in rgb(value))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    """The WCAG 2.x contrast ratio of two colours."""
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# A detached element computes every colour as "", and the shop's lists are
# rebuilt with replaceChildren: the locator can match a node that is replaced
# before the script runs. The script answers null then, and style() asks again.
_STYLE = """(el) => {
  if (!el.isConnected) return null;
  const s = getComputedStyle(el);
  let surface = null;
  for (let n = el; n && !surface; n = n.parentElement) {
    const c = getComputedStyle(n).backgroundColor;
    if (c !== "rgba(0, 0, 0, 0)" && c !== "transparent") surface = c;
  }
  return {
    color: s.color,
    background: s.backgroundColor,
    border: s.borderTopColor,
    shadow: s.boxShadow,
    surface: surface || getComputedStyle(document.body).backgroundColor,
  };
}"""


def style(locator) -> dict[str, str]:
    """The computed colours of the element `locator` matches, and the
    background of its nearest ancestor-or-self that paints one (the page's
    if none)."""
    for _ in range(STYLE_TRIES):
        got = locator.evaluate(_STYLE)
        if got is not None:
            return got
        time.sleep(0.1)
    raise AssertionError(f"{locator} was replaced on each of {STYLE_TRIES} reads")

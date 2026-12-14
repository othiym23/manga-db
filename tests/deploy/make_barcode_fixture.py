"""Draws tests/deploy/fixtures/ean13-978-192.png: a 書籍JAN pair as printed on
a Japanese book's back cover, the ISBN's EAN-13 above the 192 price code's
(shopping-pwa design D15: the decoder is fed this through
`BarcodeDetector.detect(ImageBitmap)`). Bars only, no digits under them;
the PNG is written with zlib, so no new dependency.

    uv run --locked python tests/deploy/make_barcode_fixture.py

Run once; the PNG is committed. Rerunning writes the same bytes.
"""

import struct
import zlib
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ean13-978-192.png"

ISBN = "9784009999992"  # the 97840099… range the shop tests number from
PRICE_CODE = "1920979006003"  # Cコード 0979, ¥600 before tax

MODULE = 3  # pixels per module
QUIET = 12  # modules of white each side (EAN-13 needs at least 11 and 7)
BAR_HEIGHT = 90
GAP = 40
MARGIN = 30

L_CODES = (
    "0001101",
    "0011001",
    "0010011",
    "0111101",
    "0100011",
    "0110001",
    "0101111",
    "0111011",
    "0110111",
    "0001011",
)
R_CODES = tuple("".join("1" if bit == "0" else "0" for bit in code) for code in L_CODES)
G_CODES = tuple(code[::-1] for code in R_CODES)
PARITY = (
    "LLLLLL",
    "LLGLGG",
    "LLGGLG",
    "LLGGGL",
    "LGLLGG",
    "LGGLLG",
    "LGGGLL",
    "LGLGLG",
    "LGLGGL",
    "LGGLGL",
)


def check_digit(stem: str) -> str:
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(stem))
    return str(-total % 10)


def modules(code: str) -> str:
    """The 95 modules of an EAN-13, as '1' (bar) and '0' (space)."""
    assert len(code) == 13 and code[12] == check_digit(code[:12]), code
    digits = [int(d) for d in code]
    parity = PARITY[digits[0]]
    left = "".join(
        (L_CODES if side == "L" else G_CODES)[d]
        for side, d in zip(parity, digits[1:7], strict=True)
    )
    right = "".join(R_CODES[d] for d in digits[7:])
    return "101" + left + "01010" + right + "101"


def png(codes: list[str]) -> bytes:
    """A grayscale PNG with each code's bars stacked, top to bottom."""
    width = (QUIET * 2 + 95) * MODULE
    white = b"\xff" * width
    rows = [white] * MARGIN
    for index, code in enumerate(codes):
        if index:
            rows += [white] * GAP
        line = "0" * QUIET + modules(code) + "0" * QUIET
        row = b"".join((b"\x00" if bit == "1" else b"\xff") * MODULE for bit in line)
        rows += [row] * BAR_HEIGHT
    rows += [white] * MARGIN

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", width, len(rows), 8, 0, 0, 0, 0)
    raw = b"".join(b"\x00" + row for row in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def main() -> None:
    FIXTURE.parent.mkdir(exist_ok=True)
    FIXTURE.write_bytes(png([ISBN, PRICE_CODE]))
    print(FIXTURE)


if __name__ == "__main__":
    main()

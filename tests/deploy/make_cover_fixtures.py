"""Writes the two stand-ins for Amazon's cover host that the shop stack test
serves in place of the network (shop-adds-polish D13, task 9.1):

- tests/deploy/fixtures/cover-299x475.jpg: a plain mid-grey baseline JPEG of
  299 × 475 px, the size of a real cover's reply. The repository is public, so
  no real cover is committed.
- tests/deploy/fixtures/cover-placeholder.gif: a 1 × 1 GIF89a of 43 bytes, the
  host's reply for an ISBN-10 it has no image for.

The live replies these copy, checked by the owner with curl on 2026-12-20:

- `https://images-na.ssl-images-amazon.com/images/P/4088725093.09.LZZZZZZZ.jpg`
  → 200, `image/jpeg`, 61608 bytes, 299 × 475 px, no redirect.
- `…/P/4825101210.09.LZZZZZZZ.jpg` → 200, `image/gif`, 43 bytes, 1 × 1: no image
  for that book on this host.
- `…/P/4999999994.09.LZZZZZZZ.jpg` (a made-up ISBN-10) → the same 43-byte GIF.

Their CORS headers, measured 2026-12-20 with `-H 'Origin: https://shop.invalid'`
(pwa-amazon-covers task 1.1): 4088725093 → `HTTP/2 200`, `content-type:
image/jpeg`, `content-length: 61608`, `cache-control: max-age=86400,public`,
`access-control-allow-origin: *`, no `vary`; 4825101210 → `HTTP/2 200`,
`content-type: image/gif`, `content-length: 43`, `cache-control:
max-age=300,public`, `access-control-allow-origin: *`, no `vary`. The stack
routes send the same `access-control-allow-origin`.

    uv run --locked python tests/deploy/make_cover_fixtures.py

Run once; both files are committed. Rerunning writes the same bytes.
"""

import struct
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"
COVER = FIXTURES / "cover-299x475.jpg"
PLACEHOLDER = FIXTURES / "cover-placeholder.gif"

WIDTH, HEIGHT = 299, 475


def _segment(marker: int, body: bytes) -> bytes:
    return struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body


def flat_jpeg(width: int, height: int) -> bytes:
    """A one-component (grey) baseline JPEG whose every sample is 128. After
    the level shift each 8 × 8 block is all zeros, so its DC difference is
    category 0 and its AC coefficients are one EOB: two 1-bit Huffman codes,
    "0" and "0", per block, and the scan is all zero bytes (no stuffing)."""
    quant = _segment(0xDB, bytes([0]) + bytes([1] * 64))
    frame = _segment(0xC0, struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00")
    # One symbol per table, coded with length 1: DC category 0, AC EOB (0x00).
    one_code = bytes([1] + [0] * 15) + b"\x00"
    huffman = _segment(0xC4, b"\x00" + one_code + b"\x10" + one_code)
    scan_header = _segment(0xDA, b"\x01\x01\x00\x00\x3f\x00")
    blocks = -(-width // 8) * -(-height // 8)
    bits = 2 * blocks
    data = bytes(-(-bits // 8))
    if bits % 8:  # pad the last byte with 1 bits, as JPEG asks
        data = data[:-1] + bytes([(1 << (8 - bits % 8)) - 1])
    return b"\xff\xd8" + quant + frame + huffman + scan_header + data + b"\xff\xd9"


# A 1 × 1 transparent GIF89a: header, screen of 1 × 1 with a 2-entry colour
# table, a graphic control extension marking index 0 transparent, the image
# descriptor and its LZW data, and the trailer: 43 bytes, as the host sends.
GIF_1X1 = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00"
    b"!\xf9\x04\x01\x00\x00\x00\x00"
    b",\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)


def main() -> None:
    assert len(GIF_1X1) == 43
    COVER.write_bytes(flat_jpeg(WIDTH, HEIGHT))
    PLACEHOLDER.write_bytes(GIF_1X1)


if __name__ == "__main__":
    main()

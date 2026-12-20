// ISBNs as scanned or typed (spec client/shopping-pwa: Scan a barcode; design
// D11). No imports and no DOM, so tests/app/test_shop_isbn.py runs it in bun;
// scan.js re-exports it.

export const ISBN_CODE = /^97[89]\d{10}$/;
const DROPPED = /^(192|491)/;

// Hyphens, the dashes U+2010–U+2015, the minus sign U+2212, the long vowel
// mark U+30FC and whitespace: what isbn_normalize removes after NFKC.
// Exported for the member-number check (receipt.js memberKey).
export const SEPARATORS = new RegExp(
  `[-${String.fromCharCode(0x2010)}-${String.fromCharCode(0x2015)}` +
    `${String.fromCharCode(0x2212)}${String.fromCharCode(0x30fc)}\\s]`,
  "g",
);

const eanCheck = (twelve) =>
  String(
    (10 -
      ([...twelve].reduce((sum, d, i) => sum + Number(d) * (i % 2 ? 3 : 1), 0) %
        10)) %
      10,
  );

// A scanned or typed code as its 13 digits, mirroring isbn_normalize: NFKC,
// upper-cased, separators removed, an ISBN-10 checked and converted; and, as
// isbn13_is_valid, the EAN-13 check digit verified. null when it is neither.
export function normalizeIsbn(raw) {
  if (raw == null) return null;
  const s = String(raw).normalize("NFKC").toUpperCase().replace(SEPARATORS, "");
  if (/^\d{13}$/.test(s)) return s[12] === eanCheck(s.slice(0, 12)) ? s : null;
  if (!/^\d{9}[\dX]$/.test(s)) return null;
  const total = [...s].reduce(
    (sum, c, i) => sum + (c === "X" ? 10 : Number(c)) * (10 - i),
    0,
  );
  if (s.slice(0, 9).includes("X") || total % 11 !== 0) return null;
  const body = `978${s.slice(0, 9)}`;
  return body + eanCheck(body);
}

// The ISBN-10 of a 978 ISBN-13, which is usually the ASIN of a Japanese
// printed book (shop-adds-polish D13); null for anything else, a 979 ISBN
// included, since it has no ISBN-10.
export function isbn10(isbn) {
  const code = String(isbn ?? "");
  if (!/^978\d{10}$/.test(code)) return null;
  const body = code.slice(3, 12);
  const total = [...body].reduce((sum, d, i) => sum + Number(d) * (10 - i), 0);
  const check = (11 - (total % 11)) % 11;
  return body + (check === 10 ? "X" : String(check));
}

// One read from the camera, given the previous one (`last`). An ISBN is
// accepted only when read twice in a row; 192 and 491 codes are dropped, and
// a 192 code asks for the upper barcode.
export function acceptCode(raw, last) {
  const code = String(raw ?? "");
  if (DROPPED.test(code)) {
    return { isbn: null, hint: code.startsWith("192") ? "upper" : null, last: null };
  }
  if (!ISBN_CODE.test(code) || normalizeIsbn(code) !== code) {
    return { isbn: null, hint: null, last: null };
  }
  return { isbn: code === last ? code : null, hint: null, last: code };
}

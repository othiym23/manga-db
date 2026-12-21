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

// The dashes normalizeIsbn folds (U+2010–U+2015, U+2212, U+30FC), as "-".
const DASHES = new RegExp(
  `[${String.fromCharCode(0x2010)}-${String.fromCharCode(0x2015)}` +
    `${String.fromCharCode(0x2212)}${String.fromCharCode(0x30fc)}]`,
  "g",
);
// One piece of text at a time: a token (digits joined by hyphens, perhaps an
// ISBN-10's X last), spaces (which keep a run going), or any other character
// (which ends the run).
const PIECES = /(\d+(?:-\d+)*(?:-?X(?!\d))?)|([ \t]+)|[^]/g;

// The valid ISBN-13s in a text (Live Text's insertion, or a paste), in order
// of first appearance, each once (shop-read-printed-isbn D2): ISBN-13s
// beginning 978 or 979, and ISBN-10s converted, each with a right check
// digit. Candidates are whole tokens of one run joined, never a token split,
// so the 日本図書コード's Cコード and price stay apart from its ISBN, and a
// misread 13 yields no ISBN-10 from its tail.
export function findIsbns(text) {
  const s = String(text ?? "").normalize("NFKC").toUpperCase().replace(DASHES, "-");
  const runs = [[]];
  for (const [, token, space] of s.matchAll(PIECES)) {
    if (token) runs.at(-1).push({ digits: token.replace(/-/g, ""), groups: token.split("-") });
    else if (!space) runs.push([]);
  }
  const found = new Set();
  for (const tokens of runs) {
    tokens.forEach((_, start) => {
      let candidate = "";
      for (const { digits, groups } of tokens.slice(start)) {
        candidate += digits;
        if (candidate.length > 13) break;
        if (candidate.length === 13 && /^97[89]\d{10}$/.test(candidate)) {
          if (normalizeIsbn(candidate) === candidate) found.add(candidate);
        } else if (candidate.length === 10 && /^\d{9}[\dX]$/.test(candidate)) {
          // The tail of a 13-digit ISBN written with spaces, not an ISBN-10.
          const before = tokens[start - 1]?.digits;
          if (before === "978" || before === "979") continue;
          // One hyphenated token is an ISBN-10 only in its 4 groups, the check
          // digit alone last, or in 3 with the check digit joined to a 7-
          // character last group (4-06-5443571): a phone number
          // (03-5395-3606) has a 4-digit last group.
          const whole = candidate === digits && groups.length > 1;
          const four = groups.length === 4 && groups[3].length === 1;
          const three = groups.length === 3 && /^\d{6}[\dX]$/.test(groups[2]);
          if (whole && !four && !three) continue;
          const isbn = normalizeIsbn(candidate);
          if (isbn) found.add(isbn);
        }
      }
    });
  }
  return [...found];
}

// The ISBNs in what was typed or put into the ISBN field (shop-read-printed-
// isbn D3). When none is found and the field's 9784 is still in front of a
// whole ISBN-13, as when Live Text's digits were inserted after it with no
// beforeinput to replace it, that ISBN-13 is taken. Only a 13-digit 978/979
// tail: 9784 before ten digits is a mistyped number, which an ISBN-10's
// check would let through once in 11.
export function typedIsbns(raw) {
  const found = findIsbns(raw);
  const tail = String(raw ?? "").slice(4);
  if (found.length > 0 || !String(raw ?? "").startsWith("9784")) return found;
  return /^97[89]\d{10}$/.test(tail) ? findIsbns(tail) : [];
}

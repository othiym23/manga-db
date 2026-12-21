// ISBNs and magazine codes as scanned or typed (spec client/shopping-pwa: Scan
// a barcode; design D11; shop-magazines D4, D5, D10). No imports and no DOM,
// so tests/app/test_shop_isbn.py runs it in bun; scan.js re-exports it.

export const ISBN_CODE = /^97[89]\d{10}$/;
// A magazine issue's 定期刊行物JANコード (491 code), before its check digit
// is checked.
export const MAGAZINE_CODE = /^491\d{10}$/;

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

// One read from the camera, given the previous one (`last`): {code, kind,
// hint, last}. An ISBN or a 491 code (`kind` "isbn" or "magazine") is
// accepted only when read twice in a row with a right check digit; a 192
// code is dropped and asks for the upper barcode (shop-magazines D10).
export function acceptCode(raw, last) {
  const code = String(raw ?? "");
  if (code.startsWith("192")) return { code: null, kind: null, hint: "upper", last: null };
  const kind = ISBN_CODE.test(code) ? "isbn" : MAGAZINE_CODE.test(code) ? "magazine" : null;
  if (kind === null || normalizeIsbn(code) !== code) {
    return { code: null, kind: null, hint: null, last: null };
  }
  return code === last
    ? { code, kind, hint: null, last: code }
    : { code: null, kind: null, hint: null, last: code };
}

// The code a frame is read for: an ISBN, else a 491 code, else the first
// (a 192 alone, which asks for the upper barcode); null for none. So the 192
// price bar under a magazine code is never read for it (D10).
export function pickCode(codes) {
  return (
    codes.find((c) => ISBN_CODE.test(c)) ??
    codes.find((c) => MAGAZINE_CODE.test(c)) ??
    codes[0] ??
    null
  );
}

// Magazine codes (shop-magazines D4) ---------------------------------------

// A 491 code read as {雑誌コード, 増刊, 月号, year, year_inferred}, or null
// when it is not a valid 491 code: `491 Y1 Z1–Z5 V1V2 Y2 C` (雑誌コード 手引き
// 2025 pp. 1, 2, 4–5, 10). From 2026 the year is 20 and Y1 Y2, 2026 or later
// (else no year and no 月号; Y1 = 1 likewise). Before 2026 (Y1 = 0) it is the
// year ending in Y2, no later than 2025, nearest `near`'s year (an ISO date;
// ties: the later), else the latest such year. The 月号 is read only in the
// 月刊誌 range (雑誌コード starting 0 or 1) and 01–12. The SQL function
// read_magazine_code and scripts/load/magazine_codes.py read the same rule,
// over tests/magazine_code_cases.json.
export function readMagazineCode(code, near = null) {
  const s = String(code ?? "");
  if (!MAGAZINE_CODE.test(s) || normalizeIsbn(s) !== s) return null;
  const y1 = Number(s[3]);
  const y2 = Number(s[11]);
  let year = null;
  if (y1 >= 2) {
    year = 2000 + 10 * y1 + y2;
    if (year < 2026) year = null;
  } else if (y1 === 0) {
    const latest = 2020 + y2 - (y2 > 5 ? 10 : 0);
    const nearYear = near == null ? null : Number(String(near).slice(0, 4));
    if (nearYear === null || nearYear >= latest) year = latest;
    else {
      const below = nearYear - ((((nearYear - y2) % 10) + 10) % 10);
      year = nearYear - below < below + 10 - nearYear ? below : below + 10;
    }
  }
  const magazine = s.slice(4, 9);
  const month = Number(s.slice(9, 11));
  const inRange = year !== null && "01".includes(magazine[0]) && month >= 1 && month <= 12;
  return {
    雑誌コード: magazine,
    増刊: Number(magazine[4]) % 2 === 0,
    月号: inRange ? month : null,
    year,
    year_inferred: y1 === 0,
  };
}

// An issue's 巻次 in the fixed 年月次 form, unpadded: 2027年1月号.
export const issueDesignation = (year, month) => `${year}年${month}月号`;

// magazine_code_lookup's rows for a 491 code, offline (D5's steps over the
// snapshot, D11): `holdings` are isbn_holding rows, `magazines`
// shop_magazine's. 1. each issue holding the code, read in its own decade
// (issue_year); 2. the magazine's issue catalogued with no code, by its
// 巻次; 3. else, when no row above has the reading's year, the reading
// itself, not catalogued, creatable when the magazine is numbered by date.
// Offline, "creatable" is numbered_by_date alone: the server may still
// refuse such a line (not_placeable), which then becomes an uncatalogued one.
// Step 2 here takes any of the 巻's 体現形 with no code, where the server
// takes its 冊子 only: isbn_holding has no キャリア種別, and the loader loads
// no digital issue.
export function magazineRows(code, holdings, magazines) {
  const reading = readMagazineCode(code);
  if (reading === null) return [];
  const magazine = magazines.find((row) => row["雑誌コード"] === reading["雑誌コード"]);
  const issue = (row, month, year, yearInferred) => ({
    ...row,
    catalogued: true,
    雑誌コード: reading["雑誌コード"],
    月号: month,
    year,
    year_inferred: yearInferred,
    creatable: false,
  });
  const byId = (a, b) => a["体現形_id"] - b["体現形_id"];
  const held = holdings
    .filter((row) => row["書籍JANコード"] === code)
    .sort(byId)
    .map((row) => issue(row, reading["月号"], row.issue_year, reading.year_inferred));
  if (!magazine || reading["月号"] === null || reading.year === null) return held;
  const designation = issueDesignation(reading.year, reading["月号"]);
  const codeless = holdings
    .filter(
      (row) =>
        row["著作_id"] === magazine["著作_id"] &&
        row["巻次"] === designation &&
        row["書籍JANコード"] == null,
    )
    .sort(byId)
    .map((row) => issue(row, reading["月号"], reading.year, reading.year_inferred));
  if (codeless.length > 0) return [...held, ...codeless];
  if (held.some((row) => row.year === reading.year)) return held;
  return [
    ...held,
    {
      体現形_id: null,
      書籍JANコード: null,
      著作_id: magazine["著作_id"],
      著作の優先タイトル: magazine["著作の優先タイトル"],
      item_statuses: [],
      catalogued: false,
      ...reading,
      creatable: magazine.numbered_by_date === true,
    },
  ];
}

// An uncatalogued issue's result (D10): `{magazine} {年月次}`, the year when
// it was inferred from a pre-2026 code, and its buttons: 「欲しい」 ("want")
// and 「カゴに入れる」 ("cart") when the issue can be created, none for a
// magazine numbered by 通巻.
export function describeIssue(row) {
  return {
    title: `${row["著作の優先タイトル"]} ${issueDesignation(row.year, row["月号"])}`,
    yearInferred: row.year_inferred ? row.year : null,
    actions: row.creatable ? ["want", "cart"] : [],
  };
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

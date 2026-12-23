// The 表紙 page's pure rules (cover-attach D2, D3, D6, D7): the groups a row
// is listed under, its two links, the list's order, and attaching a cover.
// No DOM, so bun can import it.

// The view's groups, in its order (cover_gaps.groups), and the chips' order.
export const GROUPS = ["owned", "wanted", "queued", "digital"];

// The groups a cover_gaps row is listed under, in GROUPS order.
export function groupOf(row) {
  const groups = row.groups ?? [];
  return GROUPS.filter((group) => groups.includes(group));
}

// A stored link, if it is an absolute http(s) URL; else null. The stored
// URLs come from Airtable unchecked: a `javascript:` value must never become
// a live link, and a bare host would resolve against /desk/covers/.
function webUrl(value) {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? value : null;
  } catch {
    return null;
  }
}

// The stored amazon_url, else Amazon's search for the ISBN, else none.
export function amazonLink(row) {
  const stored = webUrl(row.amazon_url);
  if (stored) return stored;
  if (!row.isbn) return null;
  return `https://www.amazon.co.jp/s?k=${encodeURIComponent(row.isbn)}`;
}

// The stored publisher_url, else the 出版社's homepage_url, else none.
export function publisherLink(row) {
  return webUrl(row.publisher_url) ?? webUrl(row.homepage_url);
}

const collator = new Intl.Collator("ja", { numeric: true });

// Compares two keys with the collator; a missing key sorts last.
function byText(a, b) {
  if (a == null || b == null) return (a == null) - (b == null);
  return collator.compare(String(a), String(b));
}

// 出版社 › シリーズ (none last), then the title, then natural 巻次 (25.2
// before 25.10), as the shop's want list; the 体現形 id breaks a tie.
export function ordered(rows) {
  const keys = ["出版社", "シリーズ", "著作の優先タイトル", "巻次"];
  return [...rows].sort((a, b) => {
    for (const key of keys) {
      const order = byText(a[key], b[key]);
      if (order) return order;
    }
    return a["体現形_id"] - b["体現形_id"];
  });
}

// ---- Attaching a cover (D3, D6, D7).

// A pasted text's URL: the text, trimmed, if it is an absolute http(s) URL;
// else null (a `javascript:` or scheme-less paste is refused, D3).
export function urlFromPaste(text) {
  return webUrl(String(text ?? "").trim());
}

// The `src` of the first <img> in an HTML fragment, its entities decoded, or
// null. A regex rather than DOMParser, so bun can run it; the result is only
// ever used through webUrl.
function imgSrc(html) {
  const match = /<img\b[^>]*?\ssrc\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/i.exec(html ?? "");
  if (!match) return null;
  const raw = match[1] ?? match[2] ?? match[3];
  return raw
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");
}

// A drop's URL (D3): the first URL of `text/uri-list` (its `#` lines are
// comments), else the `src` of the first <img> in `text/html`; null when
// neither gives an http(s) URL.
export function urlFromDrop({ uriList, html } = {}) {
  const listed = (uriList ?? "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .find((line) => line && !line.startsWith("#"));
  return webUrl(listed) ?? webUrl(imgSrc(html)?.trim());
}

// The image's format by its first bytes (D3), never by a Content-Type: the
// three types 書影.image_mime allows, else null.
export function sniff(bytes) {
  const at = (i, values) => values.every((value, j) => bytes[i + j] === value);
  if (bytes.length >= 3 && at(0, [0xff, 0xd8, 0xff])) return "image/jpeg";
  if (bytes.length >= 8 && at(0, [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) {
    return "image/png";
  }
  const ascii = (from, to) => String.fromCharCode(...bytes.slice(from, to));
  if (bytes.length >= 12 && ascii(0, 4) === "RIFF" && ascii(8, 12) === "WEBP") {
    return "image/webp";
  }
  return null;
}

// Amazon's image hosts (D6).
export const defaultAmazonHost = (host) =>
  /(^|\.)(media-amazon|images-amazon|ssl-images-amazon)\.com$/i.test(host);

// The URL without Amazon's size code (`81abc._SL500_.jpg` → `81abc.jpg`, D6),
// for an Amazon image host only; null when the host isn't Amazon's or the
// path has no code. `isAmazonHost` is injected so the stack test can use its
// local host.
export function withoutSizeCode(value, isAmazonHost = defaultAmazonHost) {
  let url;
  try {
    url = new URL(value);
  } catch {
    return null;
  }
  if (!isAmazonHost(url.hostname)) return null;
  const path = url.pathname.replace(/\._[^/.]+_(\.[A-Za-z0-9]+)$/, "$1");
  if (path === url.pathname) return null;
  url.pathname = path;
  return url.href;
}

// Which of two decoded sizes is larger by pixel area; a tie keeps "a", the
// pasted one (D6).
export const larger = (a, b) => (b.w * b.h > a.w * a.h ? "b" : "a");

// A long edge under 1,000 px is warned about, never refused (D6).
export const isSmall = ({ w, h }) => Math.max(w, h) < 1000;

const EXTENSIONS = { "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp" };

// `<体現形_id>/<sha256>.<ext>`, as scripts/load/storage.py object_path (D7).
export const objectPath = (id, sha256hex, mime) => `${id}/${sha256hex}.${EXTENSIONS[mime]}`;

// A bytea as PostgREST's JSON gives it (`\x` then hex) as bytes; null for
// anything else. PostgREST v14 refuses `Accept: application/octet-stream` on
// a table read (PGRST107, checked on the stack 2026-12-22), so the queue's
// bytes come this way (D4 meant them raw).
export function bytesFromHex(text) {
  if (typeof text !== "string" || !text.startsWith("\\x")) return null;
  // A flat character class: a 10 MiB image is a 20 MB string here.
  const hex = text.slice(2);
  if (hex.length % 2 || !/^[0-9a-fA-F]*$/.test(hex)) return null;
  const bytes = new Uint8Array(hex.length / 2);
  for (let i = 0; i < bytes.length; i += 1) {
    bytes[i] = Number.parseInt(hex.slice(2 * i, 2 * i + 2), 16);
  }
  return bytes;
}

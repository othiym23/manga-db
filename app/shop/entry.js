// The 同人誌 entry's rules on the device (change doujinshi-entry D3, D8,
// D10, D14–D16; spec client/shopping-pwa, "A 同人誌 is entered from the
// market"). Pure: dates and the status default, readings, the duplicate check,
// the record_doujinshi payload, the local rows shown until the next snapshot,
// and the form field a refusal names. The view is entry-form.js.
import { OWNED_STATUSES } from "./cache.js";
import { fold } from "./search.js";

// The device's own date, "YYYY-MM-DD": toISOString would give UTC's, the day
// before in Japan until 09:00 (Review Focus 4).
export function todayOf(now) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

// The iteration of a 即売会 with a 回次, from the snapshot's 即売会_回次.
export function iterationOf(iterations, 即売会_id, 回次) {
  return (
    iterations.find((r) => r.即売会_id === 即売会_id && Number(r.回次) === Number(回次)) ?? null
  );
}

// Every day of an iteration's schedule, sorted. PostgREST embeds the
// one-to-one 即売会_回次_開催 as an object (or null); an array is read too.
export function scheduleDays(iteration) {
  const days = new Set();
  for (const held of [iteration?.即売会_回次_開催].flat()) {
    if (!held?.first_day || !held?.last_day) continue;
    const day = new Date(`${held.first_day}T00:00:00Z`);
    const last = new Date(`${held.last_day}T00:00:00Z`);
    for (; day <= last; day.setUTCDate(day.getUTCDate() + 1)) {
      days.add(day.toISOString().slice(0, 10));
    }
  }
  return [...days].sort();
}

// The date control (D14): the schedule's days, today chosen when it is one of
// them, else the first; with none, any date, today by default.
export function dateChoice(days, today) {
  if (days.length === 0) return { mode: "any", days: [], chosen: today };
  return { mode: "days", days, chosen: days.includes(today) ? today : days[0] };
}

// The status default: bought today, else wanted (D14).
export const defaultStatus = (date, today) => (date === today ? "purchased" : "want");

// A purchase date's time: noon in Japan, which keeps the calendar day in
// every zone from UTC−3 to UTC+14 (D8).
export const noonTokyo = (date) => `${date}T12:00:00+09:00`;

// The iPhone's kana keyboard types hiragana. NFKC first (half-width
// katakana, U+3000, and compatibility forms such as ゟ, which become
// hiragana), then each hiragana becomes its katakana (U+3041–U+3096, +0x60).
// Untrimmed, for the reading field as it is typed: a trim there would eat
// the space after a 「, 」 still being typed (entry-form.js).
export function kanaReading(text) {
  return String(text ?? "").normalize("NFKC").replace(/[\u3041-\u3096]/g, (c) =>
    String.fromCharCode(c.charCodeAt(0) + 0x60),
  );
}

// The reading as sent: kanaReading's, trimmed.
export function normalizeReading(text) {
  return kanaReading(text).trim();
}

// name_reading's four CHECKs (manga.sql), reported in this order: a katakana
// letter, the scripts NDL readings exclude, 「, 」 at most once and
// well-formed, no white space at either end and no control character.
const HAS_KATAKANA = /[\u30A1-\u30FA]/;
const BAD_SCRIPT = /[\u3040-\u309F\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF\uFF01-\uFF5E\uFF61-\uFF9F]/;
const BAD_COMMA = /,($| {2}|[^ ])/;
const BAD_ENDS = /^\s|\s$/;
const CONTROL = /[\u0000-\u001F\u007F-\u009F]/;

export function readingProblem(text) {
  const value = String(text ?? "");
  if (!HAS_KATAKANA.test(value)) return "katakana";
  if (BAD_SCRIPT.test(value)) return "script";
  if (BAD_COMMA.test(value) || value.split(", ").length > 2) return "comma";
  if (BAD_ENDS.test(value) || CONTROL.test(value)) return "trim";
  return null;
}

// The unknown stand-in's サークル_id, from the snapshot's stand_in_circle
// rows: an entry with no circle is recorded under it (D3).
export const unknownStandIn = (standIns = []) =>
  standIns.find((row) => row.kind === "unknown")?.サークル_id ?? null;

// A held 同人誌 like the entry (D16): the same title after NFKC, case
// folding and trimming, and the same first circle (a new circle by its local
// id; with none chosen, the unknown stand-in). `books` are 同人誌_一覧 rows,
// local ones included; `standIns` the snapshot's stand_in_circle rows.
export function findDuplicate({ title, firstCircle }, books, standIns = []) {
  const first = firstCircle ?? unknownStandIn(standIns);
  if (first == null) return null;
  const wanted = fold(title).trim();
  return (
    books.find((b) => (b.サークル_id ?? [])[0] === first && fold(b.title).trim() === wanted) ?? null
  );
}

// ASCII white space and U+3000, as the server trims a title (D3).
const trimEntry = (text) => String(text ?? "").replace(/^[\s\u3000]+|[\s\u3000]+$/g, "");

// A chosen circle: a snapshot サークル row, or one made on this device (it
// carries client_key), sent whole every time so the server creates it once
// (D5).
function circleOf(row) {
  if (!row.client_key) return { サークル_id: row.id };
  const made = {
    key: row.client_key,
    優先名称: trimEntry(row.優先名称),
    優先名称の読み: normalizeReading(row.優先名称の読み),
  };
  const romaji = trimEntry(row.優先名称_ローマ字読み形);
  if (romaji) made.優先名称_ローマ字読み形 = romaji;
  return { new: made };
}

// record_doujinshi's entry (D3) from the form's fields:
// {title, 成人指定, status, date, backIssue, circles, event: {即売会, 回次} | null}.
// The date is the publication date unless 「既刊」 is on, and the purchase
// date of a purchased copy only.
export function entryPayload(form) {
  const entry = {
    title: trimEntry(form.title),
    成人指定: form.成人指定,
    status: form.status,
  };
  if (!form.backIssue) entry.publication_date = form.date;
  if (form.status === "purchased") entry.purchase_date = form.date;
  entry.circles = (form.circles ?? []).map(circleOf);
  if (form.event?.即売会) entry.event = { 即売会: form.event.即売会, 回次: Number(form.event.回次) };
  return entry;
}

// The rows shown until the next snapshot replaces them (D15): a 同人誌_一覧
// row, a doujinshi_purchase_list row for a pending or wanted copy, and a
// サークル row per new circle. `ids` are the local (negative) ids kept on the
// queued entry: {同人誌_id, 個別資料_id, circles: {key: id}}. `ctx` holds the
// snapshot's 成人指定 (ratings), 即売会 (events), 即売会_回次 (iterations),
// サークル (circles) and stand_in_circle (standIns): an entry with no circle
// links the unknown stand-in, as the server does. The access point is the
// server's to make, so null.
export function localRows(
  payload,
  ids,
  { ratings = [], events = [], iterations = [], circles = [], standIns = [] },
) {
  const nameOf = (id) => circles.find((s) => s.id === id)?.優先名称 ?? null;
  const unknown = unknownStandIn(standIns);
  const chosen = payload.circles.map((c) =>
    c.new
      ? { id: ids.circles[c.new.key], name: c.new.優先名称 }
      : { id: c.サークル_id, name: nameOf(c.サークル_id) },
  );
  const linked =
    chosen.length === 0 && unknown != null ? [{ id: unknown, name: nameOf(unknown) }] : chosen;
  const event = payload.event ? events.find((e) => e.優先名称 === payload.event.即売会) : null;
  const iteration = event ? iterationOf(iterations, event.id, payload.event.回次) : null;
  const rating = ratings.find((r) => r.name === payload.成人指定);
  const shared = {
    同人誌_id: ids.同人誌_id,
    title: payload.title,
    "典拠形アクセス・ポイント": null,
    サークル_id: linked.map((c) => c.id),
    サークル: linked.map((c) => c.name),
    即売会_回次_id: iteration?.id ?? null,
    即売会: payload.event?.即売会 ?? null,
    回次: payload.event?.回次 ?? null,
    成人指定: payload.成人指定,
    informal_name: rating?.informal_name ?? null,
  };
  const list = {
    ...shared,
    成人指定_未確認: false,
    publication_date: payload.publication_date ?? null,
    purchase_url: null,
    著作_id: [],
    所蔵: OWNED_STATUSES.includes(payload.status),
    個別資料_id: [ids.個別資料_id],
    item_statuses: [payload.status],
  };
  const wanted = ["pending", "want"].includes(payload.status)
    ? {
        個別資料_id: ids.個別資料_id,
        status: payload.status,
        notes: null,
        ...shared,
      }
    : null;
  const made = payload.circles
    .filter((c) => c.new)
    .map(({ new: c }) => ({
      id: ids.circles[c.key],
      優先名称: c.優先名称,
      優先名称の読み: c.優先名称の読み,
      優先名称_ローマ字読み形: c.優先名称_ローマ字読み形 ?? null,
      client_key: c.key,
    }));
  return { list, wanted, circles: made };
}

// The form field a refusal's DETAIL names (record_doujinshi's 22023 paths,
// D10), as an i18n key; null for any other (the message is shown instead).
export function refusalField(details) {
  const path = String(details ?? "");
  if (path === "title") return "entry.title";
  if (path === "成人指定") return "entry.rating";
  if (path === "status") return "entry.status";
  if (path === "purchase_date" || path === "publication_date") return "entry.date";
  if (path === "event.回次") return "entry.round";
  if (path === "event" || path.startsWith("event.")) return "entry.event";
  const circle = /^circles(?:\[\d+\](.*))?$/.exec(path);
  if (!circle) return null;
  if (circle[1] === ".優先名称") return "entry.circleName";
  if (circle[1] === ".優先名称の読み") return "entry.reading";
  if (circle[1] === ".優先名称_ローマ字読み形") return "entry.romaji";
  return "entry.circle";
}

// The cover photo (change doujinshi-entry part two, D18, D20, D22).

// Storage's object path for a 同人誌's cover: <同人誌_id>/<sha256 hex of the
// stored bytes>.<ext>, as scripts/load/storage.py's object_path; the ext
// follows the stored bytes' MIME type, and attach_doujinshi_cover (D21)
// refuses any other path. A type it doesn't know throws (TypeError), rather
// than give a path ending ".undefined".
const COVER_EXTENSIONS = { "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp" };
export function coverPath(同人誌_id, sha256, type) {
  const ext = Object.hasOwn(COVER_EXTENSIONS, type) ? COVER_EXTENSIONS[type] : null;
  if (!ext) throw new TypeError(`no cover path for type ${type}`);
  return `${同人誌_id}/${sha256}.${ext}`;
}

// The order 成人指定 are offered in, by the entry form and the card editor
// (shop-card-edit D8): by JPRO code, then name. `a` and `b` are the
// snapshot's 成人指定 rows.
export function byRatingOrder(a, b) {
  return a.jpro_code.localeCompare(b.jpro_code) || a.name.localeCompare(b.name);
}

// Whether a rating blurs the photo (D22): the JPRO codes 03 (成人向け（性）)
// and 04 (成人向け（暴力）). `ratings` are the snapshot's 成人指定 rows.
export function isAdult(name, ratings) {
  const code = ratings.find((r) => r.name === name)?.jpro_code;
  return code === "03" || code === "04";
}

// Whether Storage's reply to an upload says the object is already there, which
// counts as uploaded (the path holds its own digest). Storage answers a
// duplicate with HTTP 400 and a body {statusCode: "409", error: "Duplicate",
// code: "KeyAlreadyExists"}: captured live, local stack, 2026-12-23
// (tests/deploy/fixtures/storage_duplicate.json). Read as
// scripts/load/storage.py's _already_exists does: a 409 status, or a body
// (an object, or its JSON text) whose statusCode is 409.
export function uploadedAlready(status, body) {
  if (status === 409) return true;
  let parsed = body;
  if (typeof body === "string") {
    try {
      parsed = JSON.parse(body);
    } catch {
      return false;
    }
  }
  return parsed !== null && typeof parsed === "object" && String(parsed.statusCode) === "409";
}

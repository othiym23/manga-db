// The 会計 board's arithmetic, clocks and shapes (spec client/shopping-pwa:
// Checkout records the purchase; receipt-details design D9, D12, D13). Pure:
// no DOM and no IndexedDB, so bun runs it (tests/app/test_shop_receipt.py).

import { SEPARATORS } from "./isbn.js";

// Each currency's minor units per unit: whole yen, and cents.
const MINOR = { jpy: 1, usd: 100 };

const SIGN = { jpy: "¥", usd: "$" };

export const currencySign = (currency) => SIGN[currency] ?? SIGN.jpy;

// Money as typed, in the receipt's currency: blank is null; full-width
// digits, ¥/$ and commas are folded by NFKC and dropped. Yen is a whole
// number; dollars take up to 2 decimals. At most 8 digits before the point:
// amounts are numeric(10,2), and a longer one would refuse the whole receipt
// (22003). Anything else is NaN.
export function parseMoney(text, currency) {
  const plain = String(text ?? "")
    .normalize("NFKC")
    .replace(/[¥$,\s]/g, "");
  if (plain === "") return null;
  const pattern = currency === "usd" ? /^[0-9]{1,8}(\.[0-9]{1,2})?$/ : /^[0-9]{1,8}$/;
  return pattern.test(plain) ? Number(plain) : NaN;
}

// An amount as the board shows it: ¥1,430, $87.93.
export function formatMoney(amount, currency) {
  const digits = currency === "usd" ? 2 : 0;
  const text = amount.toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return `${currencySign(currency)}${text}`;
}

// An amount in minor units (an integer: yen, or cents).
const toMinor = (amount, currency) => Math.round(amount * MINOR[currency]);
const fromMinor = (minor, currency) => minor / MINOR[currency];

// `percent` of `price`, rounded half up to the currency's unit (design D13:
// 10% of $44.99 is $4.50, of ¥638 ¥64), in integer arithmetic on minor units
// and thousandths of a percent, since the float product can land below the
// half (15% of $4.10 is $0.615, which floats make 0.61).
export function discountFor(price, percent, currency) {
  const scaled = BigInt(toMinor(price, currency)) * BigInt(Math.round(percent * 1000));
  const whole = 100n * 1000n;
  return fromMinor(Number((2n * scaled + whole) / (2n * whole)), currency);
}

// 明細の合計: each priced line's price less its discount, plus the tax when
// the prices exclude it. Blank prices add nothing. `lines` are {price,
// discount}, each a number or null. Null when the prices exclude tax and no
// tax is entered: the sum would not be the receipt's (as derived_total, D5).
export function boardTotal(lines, tax, pricesExcludeTax, currency = "jpy") {
  if (pricesExcludeTax && tax == null) return null;
  let minor = 0;
  for (const { price, discount } of lines) {
    if (price == null) continue;
    minor += toMinor(price, currency) - toMinor(discount ?? 0, currency);
  }
  if (pricesExcludeTax) minor += toMinor(tax, currency);
  return fromMinor(minor, currency);
}

// Tax from the total, and the rate from the tax (design D23; owner,
// 2026-12-20: "the app should be able to prefill the tax paid and calculate
// the tax rate") --------------------------------------------------------------

// The lines' net (prices less discounts) in minor units, or null unless
// there is a line and every line has a price: a blank price would make the
// net, and so the tax or rate read from it, wrong.
function netMinor(lines, currency) {
  if (lines.length === 0 || lines.some((line) => line.price == null)) return null;
  let minor = 0;
  for (const { price, discount } of lines) {
    minor += toMinor(price, currency) - toMinor(discount ?? 0, currency);
  }
  return minor;
}

// The tax a receipt whose prices exclude tax charged: its total less the
// lines' net. Null when the prices include tax (the total is the net, and
// the tax inside it is the receipt's to print), with no total, with a blank
// price, or when the difference is not above zero.
export function taxFromTotal(lines, total, pricesExcludeTax, currency = "jpy") {
  if (!pricesExcludeTax || total == null) return null;
  const net = netMinor(lines, currency);
  if (net === null) return null;
  const tax = toMinor(total, currency) - net;
  return tax > 0 ? fromMinor(tax, currency) : null;
}

// The rate a tax implies, as a percentage rounded half up to 3 places: the
// tax over the base it was charged on, which is the lines' net when the
// prices exclude tax and the net less the tax when they include it. Null
// with no tax, a blank price, no base above zero, or a rate of 100 or more
// (purchase_tax.rate is under 100). 1.63 on 18.88 is 8.633.
export function rateFromTax(lines, tax, pricesExcludeTax, currency = "jpy") {
  if (tax == null) return null;
  const net = netMinor(lines, currency);
  if (net === null) return null;
  const taxMinor = toMinor(tax, currency);
  const base = pricesExcludeTax ? net : net - taxMinor;
  if (base <= 0) return null;
  // Thousandths of a percent: tax × 100 × 1000 / base, half up.
  const scaled = BigInt(taxMinor) * 100000n;
  const thousandths = Number((2n * scaled + BigInt(base)) / (2n * BigInt(base)));
  return thousandths < 100000 ? thousandths / 1000 : null;
}

// Clocks (design D10, D13) ----------------------------------------------------

const formatters = new Map();

function formatter(zone) {
  if (!formatters.has(zone)) {
    formatters.set(
      zone,
      new Intl.DateTimeFormat("en-US", {
        timeZone: zone,
        hourCycle: "h23",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      }),
    );
  }
  return formatters.get(zone);
}

// The wall time in `zone` at instant `ms`, as {year, month, day, hour,
// minute, second}.
function wallParts(ms, zone) {
  const parts = {};
  for (const { type, value } of formatter(zone).formatToParts(new Date(ms))) {
    if (type !== "literal") parts[type] = Number(value);
  }
  return parts;
}

const wallMs = (p) => Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second ?? 0);

// How far `zone`'s clock is ahead of UTC at instant `ms`, in ms.
function offsetAt(ms, zone) {
  const whole = Math.floor(ms / 1000) * 1000;
  return wallMs(wallParts(whole, zone)) - whole;
}

const WALL = /^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2})(?::([0-9]{2}))?/;

// A datetime-local value (YYYY-MM-DDTHH:MM, seconds optional) read on
// `zone`'s clock, as an instant; an invalid value is an invalid Date. A time
// that the clock skips (a daylight-saving gap) moves forward by the gap: 02:30
// on the morning Los Angeles springs forward is 03:30 PDT (Review Focus 5).
export function wallTimeToInstant(local, zone) {
  const m = WALL.exec(String(local ?? ""));
  if (!m) return new Date(NaN);
  const [year, month, day, hour, minute, second] = m.slice(1).map((v) => Number(v ?? 0));
  const wall = wallMs({ year, month, day, hour, minute, second });
  if (Number.isNaN(wall)) return new Date(NaN);
  // The offset at the wall time read as UTC, then at the instant that gives.
  const guess = wall - offsetAt(wall, zone);
  const better = wall - offsetAt(guess, zone);
  const candidates = [guess, better].sort((x, y) => x - y);
  const exact = candidates.find((ms) => wallMs(wallParts(ms, zone)) === wall);
  // None reads back in a gap: the later instant is the offset before the
  // change, which reads as the wall time pushed forward by the gap.
  return new Date(exact ?? candidates[1]);
}

// The zone of a store added on the device: its country's, as
// default_time_zone gives it for the two countries the form offers.
const COUNTRY_ZONE = { jp: "Asia/Tokyo", us: "America/Los_Angeles" };

export const deviceZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;

// A store's zone: its own, else its country's, else the device's.
export const storeZone = (store) =>
  store?.time_zone ?? COUNTRY_ZONE[store?.country] ?? deviceZone();

const two = (n) => String(n).padStart(2, "0");

// An instant as `zone`'s wall time, in the form a datetime-local input takes
// to the minute (YYYY-MM-DDTHH:MM).
export function instantToWallTime(instant, zone) {
  const p = wallParts(instant.getTime(), zone);
  return `${p.year}-${two(p.month)}-${two(p.day)}T${two(p.hour)}:${two(p.minute)}`;
}

// Store names (design D9) ----------------------------------------------------

// Kana or kanji, as the migration's and the stores loader's splits read them.
const JAPANESE = /[ぁ-ゟ゠-ヿ㐀-䶿一-鿿々〆ｦ-ﾟ]/u;
const BRACKETED = /^(.*\S)\s*[(（](.+)[)）]$/su;

// A store's one-line title as its two names: "English (日本語)" splits at the
// bracket; a title with no kana or kanji is the English name alone; any other
// title is both, for the owner to correct in Studio.
export function splitStoreName(title) {
  const text = String(title ?? "").trim();
  const m = BRACKETED.exec(text);
  if (m && JAPANESE.test(m[2])) return { english_name: m[1], japanese_name: m[2].trim() };
  if (!JAPANESE.test(text)) return { english_name: text, japanese_name: null };
  return { english_name: text, japanese_name: text };
}

// Queued payloads (design D13, pre-flight C8) --------------------------------

// A record_purchase payload queued by the app before receipt-details (yen
// only: total_jpy, tax_jpy, each line's price_jpy, and a new store's one
// new_store_title) in record_purchase's new shape: yen, one tax row at 10%,
// and the title split into its two names. A payload already in the new shape
// (it names its currency) is returned as it is.
export function translateQueuedPurchase(payload) {
  if (payload == null) return payload;
  return withPurchasePlan(Object.hasOwn(payload, "currency") ? payload : fromYenOnly(payload));
}

function fromYenOnly(payload) {
  const { total_jpy, tax_jpy, new_store_title, new_store_location, lines, ...rest } = payload;
  const out = {
    ...rest,
    currency: "jpy",
    lines: (lines ?? []).map(({ price_jpy, ...line }) => ({ ...line, price: price_jpy ?? null })),
    total: total_jpy ?? null,
    taxes: tax_jpy == null ? [] : [{ rate: 10, tax: tax_jpy }],
    prices_exclude_tax: false,
    tax_free: false,
  };
  if (new_store_title != null) {
    const { english_name, japanese_name } = splitStoreName(new_store_title);
    out["小売店_id"] = null;
    out.new_store_english_name = english_name;
    out.new_store_japanese_name = japanese_name;
    out.new_store_location = new_store_location ?? null;
  }
  return out;
}

// A payload queued before discount-plan names each discount and may give its
// program (discount_program_id per discount): the purchase takes the program
// once, and each discount is its amount (discount-plan design D3, D6). One
// whose discounts name two programs is left as it is, for record_purchase to
// refuse, naming the line.
function withPurchasePlan(payload) {
  const lines = payload.lines ?? [];
  const discounts = lines.flatMap((line) => line.discounts ?? []);
  const named = (d) => Object.hasOwn(d, "name") || Object.hasOwn(d, "program_id");
  if (!discounts.some(named)) return payload;
  const programs = new Set(discounts.map((d) => d.program_id).filter((id) => id != null));
  if (payload.discount_program_id != null) programs.add(payload.discount_program_id);
  if (programs.size > 1) return payload;
  return {
    ...payload,
    discount_program_id: [...programs][0] ?? null,
    lines: lines.map((line) =>
      line.discounts === undefined
        ? line
        : { ...line, discounts: line.discounts.map(({ amount }) => ({ amount })) },
    ),
  };
}

// The discount plan a board at `store` (an option's value) starts with: the
// one program that covers it (`programStores`, the discount_program_store
// rows), else none, as with no program or several (discount-plan design D4).
// A store kept only on the device is covered by none.
export function storePlan(store, programStores) {
  const covering = programStores.filter((row) => String(row["小売店_id"]) === String(store));
  return covering.length === 1 ? covering[0].discount_program_id : null;
}

// Receipt and member numbers (purchase-transaction-number) ------------------

// A number as printed on a receipt or member card, cleaned as the server's
// clean_printed_number cleans it: NFKC, then space, tab, CR and LF trimmed
// from both ends; blank is null (design D2). Not String.prototype.trim(),
// which also strips U+FEFF and U+0085, which the server keeps: the board's
// clash hold compares this with the refused number, so the two must agree
// (tests/printed_number_cases.json).
export function cleanReceiptNumber(raw) {
  if (raw == null) return null;
  const clean = String(raw)
    .normalize("NFKC")
    .replace(/^[ \t\r\n]+|[ \t\r\n]+$/g, "");
  return clean === "" ? null : clean;
}

// A member number as compared: cleaned, upper case, without white space or
// hyphens (the separators isbn.js drops), so 「12345678」, 「1234 5678」 and
// 「1234-5678」 are one number (design D9, owner answer 3).
export const memberKey = (raw) =>
  (cleanReceiptNumber(raw) ?? "").toUpperCase().replace(SEPARATORS, "");

// The member-number row of the board's plan (`planId`, a menu value or an id)
// when `number` is that plan's member number, else null: no plan, a plan with
// no member number, or another number (design D9). `members` are the
// discount_program_member_number rows the device holds.
export function memberPlanFor(number, planId, members) {
  if (planId == null || planId === "") return null;
  const key = memberKey(number);
  if (key === "") return null;
  const row = (members ?? []).find((m) => String(m.discount_program_id) === String(planId));
  return row && memberKey(row.member_number) === key ? row : null;
}

// `template` with its "{name}" filled by `value` taken literally: a string
// replacement would read $& or $' in a plan's name as a pattern.
export const fillLabel = (template, name, value) => template.split(`{${name}}`).join(String(value));

// A purchase refused because a 購入 at its store, time and number is already
// recorded (23505 on 購入_natural_key, #307): "timeClash" when the refused
// payload has no number (ask for one, or another time), "numberClash" when it
// has one (this receipt may be recorded already); else null. The 23505 names
// only the constraint, so the payload decides (design D8).
export function clashKind(reason, payload) {
  if (reason?.code !== "23505" || !String(reason?.message ?? "").includes("購入_natural_key")) {
    return null;
  }
  return payload?.store_transaction_id != null ? "numberClash" : "timeClash";
}

// ---- Plan fees (plan-fees design D1, D3, D4). A period is a discount_program_fee
// row {period_start, period_end, currency, amount, notes}; dates are
// "YYYY-MM-DD" strings, which compare in order as strings. Date arithmetic is
// on UTC parts, never the device's zone.

// `programId`'s periods, newest start first.
export function periodsOf(fees, programId) {
  return (fees ?? [])
    .filter((f) => String(f.discount_program_id) === String(programId))
    .sort((a, b) => (a.period_start < b.period_start ? 1 : a.period_start > b.period_start ? -1 : 0));
}

// Where `date` stands against the periods (D4): `current` is the period
// covering it; `lapsedAfter` the latest end before it when none covers it;
// `beforeFirst` is true when periods exist and all start after it, a state of
// its own: nothing had lapsed yet, so nothing is shown (spec "A purchase dated
// before the first period").
export function periodStatus(periods, date) {
  const list = periods ?? [];
  const current = list.find((p) => p.period_start <= date && date <= p.period_end) ?? null;
  if (current || list.length === 0) return { current, lapsedAfter: null, beforeFirst: false };
  const ended = list.map((p) => p.period_end).filter((end) => end < date);
  if (ended.length === 0) return { current: null, lapsedAfter: null, beforeFirst: true };
  return { current: null, lapsedAfter: ended.reduce((a, b) => (a > b ? a : b)), beforeFirst: false };
}

const utcDate = (text) => {
  const [y, m, d] = text.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
};
const dateText = (date) => date.toISOString().slice(0, 10);

// The period one year on from the one with the latest start (D3), with its
// amount and currency; with none, from `today` in `currency`, with no amount.
// "+1 year" sets the UTC year, so a start on 02-29 becomes 03-01 and the
// period ends 02-28.
export function nextPeriod(periods, today, currency) {
  const latest = (periods ?? []).reduce(
    (a, b) => (a == null || b.period_start > a.period_start ? b : a),
    null,
  );
  let start = today;
  if (latest) {
    const day = utcDate(latest.period_end);
    day.setUTCDate(day.getUTCDate() + 1);
    start = dateText(day);
  }
  const end = utcDate(start);
  end.setUTCFullYear(end.getUTCFullYear() + 1);
  end.setUTCDate(end.getUTCDate() - 1);
  return {
    period_start: start,
    period_end: dateText(end),
    currency: latest ? latest.currency : currency,
    amount: latest ? latest.amount : null,
  };
}

// Why the form must not send `period`, as a message key, or null: the dates
// are missing or reversed, no amount above 0 once rounded to cents (the
// column's numeric(10,2): $0.004 would be stored as 0), or a fraction of a
// yen (as the table's CHECKs, which the server also returns as 23514).
export function periodProblem(period) {
  const { period_start: start, period_end: end, currency, amount } = period;
  if (!start || !end || end < start) return "planFeeDates";
  if (amount == null || Number.isNaN(amount) || !(cents(amount) > 0)) return "planFeeAmountMissing";
  if (currency === "jpy" && !Number.isInteger(amount)) return "planFeeYen";
  return null;
}

const cents = (amount) => Math.round(amount * 100);
const noteOf = (notes) => (notes ?? "").trim() || null;
const sameFee = (a, b) =>
  a.period_start === b.period_start &&
  a.period_end === b.period_end &&
  a.currency === b.currency &&
  cents(a.amount) === cents(b.amount) &&
  noteOf(a.notes) === noteOf(b.notes);

// save_discount_program's fee_changes (design D1) from the form's rows
// {original_start, deleted, period}: only the rows deleted, changed from
// `original` (the snapshot's periods) or added, deletes first, then changes,
// then adds. A row added and deleted before saving is nothing.
export function feeChanges(original, rows) {
  const deletes = [];
  const changes = [];
  const adds = [];
  for (const { original_start: from, deleted, period } of rows) {
    if (from == null) {
      if (!deleted) adds.push(entryOf(period));
      continue;
    }
    if (deleted) {
      deletes.push({ original_start: from, delete: true });
      continue;
    }
    const was = original.find((p) => p.period_start === from);
    if (was && sameFee(was, period)) continue;
    changes.push({ original_start: from, ...entryOf(period) });
  }
  return [...deletes, ...changes, ...adds];
}

const entryOf = (p) => ({
  period_start: p.period_start,
  period_end: p.period_end,
  currency: p.currency,
  amount: p.amount,
  notes: noteOf(p.notes),
});

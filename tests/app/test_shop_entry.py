"""app/shop/entry.js's pure rules for the 同人誌 entry form, run in bun with
auth.js and idb.js stubbed (cache.js and search.js load for OWNED_STATUSES
and fold). Spec client/shopping-pwa, "A 同人誌 is entered from the market";
change doujinshi-entry D3, D8, D10, D14–D16. One bun process, under
TZ=Asia/Tokyo, answers every case."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ENTRY_JS = Path(__file__).resolve().parents[2] / "app" / "shop" / "entry.js"

FIXTURES = ENTRY_JS.parents[2] / "tests" / "deploy" / "fixtures"
DUPLICATE = FIXTURES / "storage_duplicate.json"
REFUSED = FIXTURES / "storage_refused.json"

SCRIPT = r"""
Bun.plugin({ name: "stub", setup(build) {
  build.onLoad({ filter: /\/app\/shop\/auth\.js$/ }, () => ({ loader: "js",
    contents: "export const db = {}; export const REQUEST_TIMEOUT_MS = 1;" +
      " export const timed = async (build, ms) => { globalThis.timedMs = ms; return {}; }; export const leftAfterAuthError = async () => false;" +
      " export const authHeaders = async () => ({});" }));
  build.onLoad({ filter: /\/app\/shop\/idb\.js$/ }, () => ({ loader: "js",
    contents: "export const del = async () => {}; export const get = async () => {};" +
      " export const keys = async () => []; export const put = async () => {};" +
      " export const tx = async () => {}; export const all = async () => [];" }));
}});
const e = await import(process.argv[1]);
const search = await import(process.argv[1].replace(/entry\.js$/, "search.js"));
const sync = await import(process.argv[1].replace(/entry\.js$/, "sync.js"));

// Dates (D14): a three-day schedule, embedded as PostgREST gives a
// one-to-one (an object), or as an array; no schedule.
const threeDays = { id: 9, 即売会_id: 1, 回次: 120,
  即売会_回次_開催: { first_day: "2030-08-10", last_day: "2030-08-12" } };
const asArray = { ...threeDays, 即売会_回次_開催: [{ first_day: "2030-08-10", last_day: "2030-08-12" }] };
const noSchedule = { id: 8, 即売会_id: 1, 回次: 110, 即売会_回次_開催: null };
const days = e.scheduleDays(threeDays);
const dates = {
  days,
  daysFromArray: e.scheduleDays(asArray),
  none: e.scheduleDays(noSchedule),
  during: e.dateChoice(days, "2030-08-11"),
  after: e.dateChoice(days, "2030-08-20"),
  any: e.dateChoice([], "2030-08-11"),
  wantLater: e.defaultStatus("2030-08-10", "2030-08-20"),
  boughtToday: e.defaultStatus("2030-08-20", "2030-08-20"),
  // 00:30 on 2026-12-30 in Japan is 15:30 UTC on the 29th (Review Focus 4).
  today: e.todayOf(new Date("2026-12-29T15:30:00Z")),
  iteration: e.iterationOf([noSchedule, threeDays], 1, 120)?.id,
  noIteration: e.iterationOf([noSchedule, threeDays], 1, 109),
  noon: e.noonTokyo("2026-12-30"),
};

// Readings (D10): the cases of name_reading in 010_collection_model.
const readings = {
  hiragana: e.normalizeReading("ねここうぼう"),
  halfWidth: e.normalizeReading("ﾈｺ"),
  spaced: e.normalizeReading("　ネコ "),
  // As typed (entry-form.js): converted, not trimmed, so 「, 」 can be typed.
  typing: e.kanaReading("やまだ, "),
  // ゟ (U+309F) is hiragana only after NFKC (より): NFKC comes first.
  yori: e.normalizeReading("ゟ"),
  verdicts: Object.fromEntries([
    "neko", "ヤマダ, Jタ", "マポロ 3ゴウ", "FLOWERCHILD", "フラワーチャイルド", "ふじタ", "藤タ",
    "ヤマダ,Jタ", "ヤマダ，Jタ", "ヤマダ, J, タ", " ネコ", "ネコ\u0007",
  ].map((text) => [text, e.readingProblem(text)])),
};

// Duplicates (D16, Review Focus 5).
const books = [
  { 同人誌_id: 1, title: "冬の本", サークル_id: [44] },
  { 同人誌_id: 2, title: "冬の本", サークル_id: [45, 44] },
  { 同人誌_id: 3, title: "SPY本", サークル_id: [44] },
  { 同人誌_id: 4, title: "夏の本", サークル_id: [45, 44] },
  { 同人誌_id: -3, title: "猫の本", サークル_id: [-7] },
  { 同人誌_id: 5, title: "誰の本", サークル_id: [1] },
];
// The stand-ins, as the snapshot's stand_in_circle holds them (with kind).
const standIns = [{ サークル_id: 1, kind: "unknown" }, { サークル_id: 2, kind: "unlisted" }];
const dup = (title, firstCircle) =>
  e.findDuplicate({ title, firstCircle }, books, standIns)?.同人誌_id ?? null;
const duplicates = {
  spaced: dup("　冬の本 ", 44),
  exact: dup("冬の本", 44),
  otherCircle: dup("冬の本", 46),
  jointFirst: dup("冬の本", 45),
  secondCircle: dup("夏の本", 44),
  width: dup("ｓｐｙ本", 44),
  newCircle: dup("猫の本", -7),
  noCircle: dup("冬の本", null),
  // No circle chosen: a book under the unknown stand-in (fix round 1).
  noCircleUnknown: dup("誰の本", null),
};

// The payload (D3).
const panda = { id: 44, 優先名称: "ぱんだ亭", 優先名称の読み: "パンダテイ", 優先名称_ローマ字読み形: null };
const neko = { id: -7, client_key: "0b8f8e0e-0000-4000-8000-000000000001", 優先名称: "ねこ工房",
               優先名称の読み: "ネココウボウ", 優先名称_ローマ字読み形: "" };
const c109 = { 即売会: "コミックマーケット", 回次: 109 };
const form = (extra) => ({ title: " 冬の本　", 成人指定: "指定なし", status: "purchased",
  date: "2026-12-30", backIssue: false, circles: [panda], event: c109, ...extra });
const payloads = {
  newToday: e.entryPayload(form({})),
  backIssue: e.entryPayload(form({ backIssue: true, event: null })),
  pending: e.entryPayload(form({ status: "pending", date: "2027-08-15" })),
  noCircle: e.entryPayload(form({ circles: [], status: "want" })),
  newCircle: e.entryPayload(form({ circles: [neko, panda], status: "want" })),
  romaji: e.entryPayload(form({ circles: [{ ...neko, 優先名称_ローマ字読み形: " Neko Koubou " }] })),
};

// Local rows (D15).
const ctx = {
  ratings: [{ name: "指定なし", jpro_code: "00", informal_name: "All ages" }],
  events: [{ id: 1, 優先名称: "コミックマーケット" }],
  iterations: [{ id: 9, 即売会_id: 1, 回次: 109 }],
  circles: [panda, { id: 1, 優先名称: "[サークル不明]" }],
  standIns,
};
const ids = { 同人誌_id: -11, 個別資料_id: -12, circles: { [neko.client_key]: -7 } };
const local = {
  purchased: e.localRows(payloads.newToday, ids, ctx),
  want: e.localRows(payloads.newCircle, ids, ctx),
  noCircle: e.localRows(payloads.noCircle, ids, ctx),
};

const fields = Object.fromEntries([
  "title", "成人指定", "status", "purchase_date", "publication_date", "circles",
  "circles[0].サークル_id", "circles[1].new.key", "circles[0].優先名称", "circles[2].優先名称の読み",
  "event", "event.即売会", "event.回次", "titel", null,
].map((d) => [String(d), e.refusalField(d)]));

// 「買いたいに戻す」 (undo-bought D1, D3, D6): the copy offered, by the
// device's status (doujinshi_purchase_list rows) first.
const book = (id, copies, statuses, extra = {}) => ({ 同人誌_id: id, title: `本${id}`,
  個別資料_id: copies, item_statuses: statuses, 所蔵: statuses.some((s) => s !== "want"), ...extra });
const deviceSays = new Map([[30, "purchased"], [40, "want"]]);
const pick = (row) => search.undoableCopy(row, deviceSays)?.個別資料_id ?? null;
const undoable = {
  purchased: pick(book(1, [10], ["purchased"])),
  firstPurchased: pick(book(2, [20, 21, 22], ["shelved", "purchased", "purchased"])),
  markedHere: pick(book(3, [30], ["want"])),
  undoneHere: pick(book(4, [40], ["purchased"])),
  shelved: pick(book(5, [50], ["shelved"])),
  local: pick(book(-6, [-60], ["purchased"])),
  bookCopy: pick({ 個別資料_id: 70, 体現形_id: 7, status: "purchased" }),
  title: search.undoableCopy(book(1, [10], ["purchased"]))?.title ?? null,
  // A 同人誌 whose copy is undone here shows as wanted, whatever 所蔵 says.
  state: search.doujinshiState(book(4, [40], ["purchased"]), deviceSays),
};

// A fake transaction over the snapshot store: get answers on a later
// microtask, in the order asked, as IndexedDB does.
function fakeTx(sources) {
  return { objectStore: () => ({
    get(name) {
      const request = {};
      queueMicrotask(() => { request.result = structuredClone(sources[name]);
        request.onsuccess?.(); });
      return request;
    },
    put(entry, name) { sources[name] = entry; },
  }) };
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const listRow = { 同人誌_id: 5, title: "冬の本", "典拠形アクセス・ポイント": "ぱんだ亭. 冬の本",
  サークル_id: [44], サークル: ["ぱんだ亭"], 即売会_回次_id: 9, 即売会: "コミックマーケット",
  回次: 109, 成人指定: "指定なし", informal_name: "All ages", 成人指定_未確認: false,
  publication_date: null, purchase_url: null, 著作_id: [], 所蔵: true,
  個別資料_id: [10, 11], item_statuses: ["purchased", "want"] };
// The refresh dropped the copy from doujinshi_purchase_list: its row comes back.
const dropped = { 同人誌_一覧: { rows: [structuredClone(listRow)] },
  doujinshi_purchase_list: { rows: [] }, shop_copy: { rows: [] } };
sync.REAPPLY.unbought(fakeTx(dropped), { id: 10 });
await settle();
// Still listed (marked on this device, not yet refreshed): only its status.
const listed = { 同人誌_一覧: { rows: [{ ...structuredClone(listRow), 所蔵: false,
  item_statuses: ["want", "want"] }] },
  doujinshi_purchase_list: { rows: [{ 個別資料_id: 10, status: "purchased", 同人誌_id: 5 }] },
  shop_copy: { rows: [] } };
sync.REAPPLY.unbought(fakeTx(listed), { id: 10 });
await settle();
// Another copy owned: 所蔵 stays.
const other = { 同人誌_一覧: { rows: [{ ...structuredClone(listRow),
  item_statuses: ["purchased", "shelved"] }] },
  doujinshi_purchase_list: { rows: [] }, shop_copy: { rows: [] } };
sync.REAPPLY.unbought(fakeTx(other), { id: 10 });
await settle();
const list = (statuses) => ({ 同人誌_一覧: [{ 個別資料_id: [10], item_statuses: statuses }] });
const reapplied = {
  dropped: { list: dropped.同人誌_一覧.rows[0], wanted: dropped.doujinshi_purchase_list.rows },
  listed: { list: listed.同人誌_一覧.rows[0], wanted: listed.doujinshi_purchase_list.rows },
  otherOwned: other.同人誌_一覧.rows[0].所蔵,
  settled: {
    want: sync.SETTLED.unbought({ id: 10 }, list(["want"])),
    purchased: sync.SETTLED.unbought({ id: 10 }, list(["purchased"])),
    wantedList: sync.SETTLED.unbought({ id: 10 },
      { doujinshi_purchase_list: [{ 個別資料_id: 10, status: "want" }] }),
  },
};

// The replay's refusals (D3): HINT changed_elsewhere as the status line,
// on_purchase kept for the attention line.
const refusal = (code, hint, details) =>
  sync.unboughtFailure({ code, hint, details, message: "refused" }, 400);
const replies = {
  changed: refusal("55000", "changed_elsewhere", "shelved"),
  onPurchase: refusal("55000", "on_purchase", "個別資料_id=10 has a purchase line"),
  notDoujinshi: refusal("22023", null, "copy_id"),
  offline: sync.unboughtFailure(new TypeError("Load failed"), 0),
};

// The cover photo (part two, D18, D19, D22). The duplicate reply is the live
// one, captured from the local stack (tests/deploy/fixtures).
const photo = await import(process.argv[1].replace(/entry\.js$/, "photo.js"));
const duplicate = JSON.parse(await Bun.file(process.argv[2]).text());
const sha = "ab".repeat(32);
const ratings = [
  { name: "指定なし", jpro_code: "00" }, { name: "指定なし（R-15）", jpro_code: "00" },
  { name: "成人向け（性）", jpro_code: "03" }, { name: "成人向け（暴力）", jpro_code: "04" },
];
const cover = {
  jpeg: e.coverPath(7, sha, "image/jpeg"),
  png: e.coverPath(7, sha, "image/png"),
  webp: e.coverPath(12, sha, "image/webp"),
  unknownType: (() => {
    try { return e.coverPath(7, sha, "image/gif"); } catch (error) { return `threw ${error.name}`; }
  })(),
  adult: ratings.map((r) => e.isAdult(r.name, ratings)),
  unknownRating: e.isAdult("不明", ratings),
  duplicateStatus: duplicate.status,
  duplicate: e.uploadedAlready(duplicate.status, duplicate.body),
  duplicateText: e.uploadedAlready(duplicate.status, JSON.stringify(duplicate.body)),
  conflict: e.uploadedAlready(409, null),
  serverError: e.uploadedAlready(500, { statusCode: "500", error: "Internal" }),
  ok: e.uploadedAlready(200, { Key: "x" }),
  noBody: e.uploadedAlready(400, null),
  sha: await photo.sha256Hex(new TextEncoder().encode("abc").buffer),
  roomNoEstimate: await photo.roomFor(new ArrayBuffer(1000)),
};
globalThis.navigator ??= {};
Object.defineProperty(globalThis.navigator, "storage", { configurable: true,
  value: { estimate: async () => ({ quota: 1000, usage: 0 }) } });
cover.roomYes = await photo.roomFor(new ArrayBuffer(500));
cover.roomNo = await photo.roomFor(new ArrayBuffer(501));
await sync.uploadCover("7/x.jpg", { type: "image/jpeg", bytes: new ArrayBuffer(1) });
cover.uploadTimeout = globalThis.timedMs;
// Refused uploads (doujinshi-photo-fixes D3), from the live replies, all 400
// with statusCode "403": every one is auth, the row-level security refusal
// too, since the cover bucket's only policy condition is aal2.
const refused = JSON.parse(await Bun.file(process.argv[3]).text());
const verdict = (reply) => {
  const got = sync.uploadOutcome({ status: reply.status, body: JSON.stringify(reply.body) });
  return got && [got.outcome, got.reason.code];
};
cover.refused = {
  policy: verdict(refused.policy),
  expired: verdict(refused.expired),
  badSignature: verdict(refused.bad_signature),
  plain401: verdict({ status: 401, body: { message: "Unauthorized" } }),
};

// #391 item 2: a sync lock wait that times out is "busy", also when the
// engine rejects with a fresh AbortError rather than the signal's reason.
const realTimeout = AbortSignal.timeout;
AbortSignal.timeout = () => AbortSignal.abort(new DOMException("timed out", "TimeoutError"));
Object.defineProperty(globalThis.navigator, "locks", { configurable: true,
  value: { request: async (_name, options) => {
    if (options.signal?.aborted) throw new DOMException("aborted", "AbortError");
  } } });
let lockWait;
try {
  lockWait = await sync.syncNow();
} catch (error) {
  lockWait = `threw ${error.name}`;
}
// Held, then the pass fails with an AbortError after the wait's 30 s: that
// is the pass's failure, not a busy lock (#391, re-review N1).
Object.defineProperty(globalThis.navigator, "locks", { configurable: true,
  value: { request: async (_name, _options, callback) => {
    await callback({ name: "shop-sync" }).catch(() => {});
    throw new DOMException("transaction aborted", "AbortError");
  } } });
let heldThenFailed;
try {
  heldThenFailed = await sync.syncNow();
} catch (error) {
  heldThenFailed = `threw ${error.name}`;
}
AbortSignal.timeout = realTimeout;
delete globalThis.navigator.locks;

console.log(JSON.stringify({ dates, readings, duplicates, payloads, local, fields, undoable,
  reapplied, replies, cover, lockWait, heldThenFailed }));
"""


@pytest.fixture(scope="module")
def answers():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(ENTRY_JS), str(DUPLICATE), str(REFUSED)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "TZ": "Asia/Tokyo"},
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_dates(answers):
    d = answers["dates"]
    three = ["2030-08-10", "2030-08-11", "2030-08-12"]
    assert d["days"] == three
    assert d["daysFromArray"] == three
    assert d["none"] == []
    # The event's days are offered; Today outside the schedule; No schedule.
    assert d["during"] == {"mode": "days", "days": three, "chosen": "2030-08-11"}
    assert d["after"] == {"mode": "days", "days": three, "chosen": "2030-08-10"}
    assert d["any"] == {"mode": "any", "days": [], "chosen": "2030-08-11"}
    assert d["wantLater"] == "want"
    assert d["boughtToday"] == "purchased"
    assert d["today"] == "2026-12-30"
    assert d["iteration"] == 9
    assert d["noIteration"] is None
    assert d["noon"] == "2026-12-30T12:00:00+09:00"


def test_readings(answers):
    r = answers["readings"]
    assert r["hiragana"] == "ネココウボウ"
    assert r["halfWidth"] == "ネコ"
    assert r["spaced"] == "ネコ"
    assert r["typing"] == "ヤマダ, "
    assert r["yori"] == "ヨリ"
    assert r["verdicts"] == {
        "neko": "katakana",
        "ヤマダ, Jタ": None,
        "マポロ 3ゴウ": None,
        "FLOWERCHILD": "katakana",
        "フラワーチャイルド": None,
        "ふじタ": "script",
        "藤タ": "script",
        "ヤマダ,Jタ": "comma",
        "ヤマダ，Jタ": "script",
        "ヤマダ, J, タ": "comma",
        " ネコ": "trim",
        "ネコ\u0007": "trim",
    }


def test_duplicates(answers):
    assert answers["duplicates"] == {
        "spaced": 1,
        "exact": 1,
        "otherCircle": None,
        "jointFirst": 2,
        "secondCircle": None,
        "width": 3,
        "newCircle": -3,
        "noCircle": None,
        "noCircleUnknown": 5,
    }


def test_payload(answers):
    p = answers["payloads"]
    allowed = {
        "title",
        "成人指定",
        "status",
        "publication_date",
        "purchase_date",
        "circles",
        "event",
    }
    assert all(set(v) <= allowed for v in p.values()), p
    assert p["newToday"] == {
        "title": "冬の本",
        "成人指定": "指定なし",
        "status": "purchased",
        "publication_date": "2026-12-30",
        "purchase_date": "2026-12-30",
        "circles": [{"サークル_id": 44}],
        "event": {"即売会": "コミックマーケット", "回次": 109},
    }
    assert p["backIssue"] == {
        "title": "冬の本",
        "成人指定": "指定なし",
        "status": "purchased",
        "purchase_date": "2026-12-30",
        "circles": [{"サークル_id": 44}],
    }
    assert p["pending"]["status"] == "pending"
    assert p["pending"]["publication_date"] == "2027-08-15"
    assert "purchase_date" not in p["pending"]
    assert p["noCircle"]["circles"] == []
    new = {
        "key": "0b8f8e0e-0000-4000-8000-000000000001",
        "優先名称": "ねこ工房",
        "優先名称の読み": "ネココウボウ",
    }
    assert p["newCircle"]["circles"] == [{"new": new}, {"サークル_id": 44}]
    assert p["romaji"]["circles"] == [
        {"new": {**new, "優先名称_ローマ字読み形": "Neko Koubou"}}
    ]


def test_local_rows(answers):
    bought, want = answers["local"]["purchased"], answers["local"]["want"]
    assert bought["list"] == {
        "同人誌_id": -11,
        "title": "冬の本",
        "典拠形アクセス・ポイント": None,
        "サークル_id": [44],
        "サークル": ["ぱんだ亭"],
        "即売会_回次_id": 9,
        "即売会": "コミックマーケット",
        "回次": 109,
        "成人指定": "指定なし",
        "informal_name": "All ages",
        "成人指定_未確認": False,
        "publication_date": "2026-12-30",
        "purchase_url": None,
        "著作_id": [],
        "所蔵": True,
        "個別資料_id": [-12],
        "item_statuses": ["purchased"],
    }
    assert bought["wanted"] is None
    assert bought["circles"] == []
    # No circle: the unknown stand-in, as the server links it.
    no_circle = answers["local"]["noCircle"]
    assert no_circle["list"]["サークル_id"] == [1]
    assert no_circle["list"]["サークル"] == ["[サークル不明]"]
    assert no_circle["wanted"]["サークル_id"] == [1]
    assert want["list"]["所蔵"] is False
    assert want["list"]["サークル_id"] == [-7, 44]
    assert want["list"]["サークル"] == ["ねこ工房", "ぱんだ亭"]
    assert want["wanted"]["個別資料_id"] == -12
    assert want["wanted"]["status"] == "want"
    assert want["wanted"]["サークル_id"] == [-7, 44]
    assert want["circles"] == [
        {
            "id": -7,
            "優先名称": "ねこ工房",
            "優先名称の読み": "ネココウボウ",
            "優先名称_ローマ字読み形": None,
            "client_key": "0b8f8e0e-0000-4000-8000-000000000001",
        }
    ]


def test_refusal_fields(answers):
    assert answers["fields"] == {
        "title": "entry.title",
        "成人指定": "entry.rating",
        "status": "entry.status",
        "purchase_date": "entry.date",
        "publication_date": "entry.date",
        "circles": "entry.circle",
        "circles[0].サークル_id": "entry.circle",
        "circles[1].new.key": "entry.circle",
        "circles[0].優先名称": "entry.circleName",
        "circles[2].優先名称の読み": "entry.reading",
        "event": "entry.event",
        "event.即売会": "entry.event",
        "event.回次": "entry.round",
        "titel": None,
        "null": None,
    }


def test_undoable_copy(answers):
    """undo-bought D1, D6: the first `purchased` copy, by the device's status
    first; none for a `shelved` copy, a local 同人誌 or a book copy."""
    assert answers["undoable"] == {
        "purchased": 10,
        "firstPurchased": 21,
        "markedHere": 30,
        "undoneHere": None,
        "shelved": None,
        "local": None,
        "bookCopy": None,
        "title": "本1",
        "state": {"state": "wanted", "status": "want", "copyId": 40},
    }


def test_unbought_reapply_and_settled(answers):
    """undo-bought D3: the copy is `want` locally, its doujinshi_purchase_list
    row put back from 同人誌_一覧 when a refresh dropped it; settled when
    the server lists it `want`."""
    got = answers["reapplied"]
    assert got["dropped"]["list"]["item_statuses"] == ["want", "want"]
    assert got["dropped"]["list"]["所蔵"] is False
    assert got["dropped"]["wanted"] == [
        {
            "個別資料_id": 10,
            "status": "want",
            "notes": None,
            "同人誌_id": 5,
            "title": "冬の本",
            "典拠形アクセス・ポイント": "ぱんだ亭. 冬の本",
            "サークル_id": [44],
            "サークル": ["ぱんだ亭"],
            "即売会_回次_id": 9,
            "即売会": "コミックマーケット",
            "回次": 109,
            "成人指定": "指定なし",
            "informal_name": "All ages",
        }
    ]
    assert got["listed"]["wanted"] == [
        {"個別資料_id": 10, "status": "want", "同人誌_id": 5}
    ]
    assert got["listed"]["list"]["所蔵"] is False
    assert got["otherOwned"] is True
    assert got["settled"] == {"want": True, "purchased": False, "wantedList": True}


def test_unbought_refusals(answers):
    """undo-bought D3: HINT changed_elsewhere becomes the changed-elsewhere
    line's {from, to, actual}; on_purchase keeps its hint for the label."""
    replies = answers["replies"]
    assert replies["changed"]["outcome"] == "attention"
    assert {k: replies["changed"]["reason"][k] for k in ("from", "to", "actual")} == {
        "from": "purchased",
        "to": "want",
        "actual": "shelved",
    }
    assert replies["onPurchase"]["outcome"] == "attention"
    assert replies["onPurchase"]["reason"]["hint"] == "on_purchase"
    assert "to" not in replies["onPurchase"]["reason"]
    assert replies["notDoujinshi"]["outcome"] == "attention"
    assert replies["offline"]["outcome"] == "stop"


def test_cover_photo_rules(answers):
    """D18, D19, D22: the object path as the loader's `object_path` (an
    unknown type throws, rather than give `.undefined`); adult
    when the rating's JPRO code is 03 or 04; Storage's duplicate reply (the
    live one: HTTP 400 whose body says statusCode "409") counts as uploaded,
    a 500 or a success does not; the digest; room to spare is half the free
    space, as `hasRoom`."""
    sha = "ab" * 32
    assert answers["cover"] == {
        "jpeg": f"7/{sha}.jpg",
        "png": f"7/{sha}.png",
        "webp": f"12/{sha}.webp",
        "unknownType": "threw TypeError",
        "adult": [False, False, True, True],
        "unknownRating": False,
        "duplicateStatus": 400,
        "duplicate": True,
        "duplicateText": True,
        "conflict": True,
        "serverError": False,
        "ok": False,
        "noBody": False,
        "sha": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        "roomNoEstimate": True,
        "roomYes": True,
        "roomNo": False,
        "uploadTimeout": 60000,
        "refused": {
            "policy": ["auth", "403"],
            "expired": ["auth", "403"],
            "badSignature": ["auth", "403"],
            "plain401": ["auth", "401"],
        },
    }


def test_lock_wait_timeout_is_busy(answers):
    # #391 item 2 (sync.js lockedPass).
    assert answers["lockWait"] == {"sent": 0, "state": "busy", "left": 0}
    # Once held, a later AbortError is the pass's own failure.
    assert answers["heldThenFailed"] == "threw AbortError"

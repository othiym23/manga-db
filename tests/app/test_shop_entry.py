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

SCRIPT = r"""
Bun.plugin({ name: "stub", setup(build) {
  build.onLoad({ filter: /\/app\/shop\/auth\.js$/ }, () => ({ loader: "js",
    contents: "export const db = {}; export const REQUEST_TIMEOUT_MS = 1;" +
      " export const timed = async () => ({});" }));
  build.onLoad({ filter: /\/app\/shop\/idb\.js$/ }, () => ({ loader: "js",
    contents: "export const del = async () => {}; export const get = async () => {};" +
      " export const keys = async () => []; export const put = async () => {};" +
      " export const tx = async () => {}; export const all = async () => [];" }));
}});
const e = await import(process.argv[1]);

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

console.log(JSON.stringify({ dates, readings, duplicates, payloads, local, fields }));
"""


@pytest.fixture(scope="module")
def answers():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(ENTRY_JS)],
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

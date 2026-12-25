"""app/shop/sync.js's card-editor writes (change shop-card-edit D6–D8, D4b),
run in bun with auth.js and idb.js stubbed and the API scripted per case:
the `note`, `rating` and `pending_status` replays, their local applies
(REAPPLY) and SETTLED rules. Spec client/shopping-pwa: "The editor changes a
copy's メモ", "The editor changes a 同人誌's 成人指定", "A discovered pending
copy's status is a 新刊 decision". One bun process answers every case."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SYNC_JS = Path(__file__).resolve().parents[2] / "app" / "shop" / "sync.js"

# The API stub: each request (db.from or db.rpc, then its chained calls) is
# recorded without its abort signal, and answers the next scripted reply.
SCRIPT = r"""
Bun.plugin({ name: "stub", setup(build) {
  build.onLoad({ filter: /\/app\/shop\/auth\.js$/ }, () => ({ loader: "js",
    contents: "export const db = globalThis.__db; export const REQUEST_TIMEOUT_MS = 1;" +
      " export const timed = async (build) => build(new AbortController().signal);" +
      " export const leftAfterAuthError = async () => false;" +
      " export const authHeaders = async () => ({});" }));
  build.onLoad({ filter: /\/app\/shop\/idb\.js$/ }, () => ({ loader: "js",
    contents: "export const del = async () => {}; export const get = async () => {};" +
      " export const keys = async () => []; export const put = async () => {};" +
      " export const tx = async () => {}; export const all = async () => [];" }));
}});

let calls = [];
let replies = [];
function request(head) {
  const call = [head];
  calls.push(call);
  const chain = new Proxy({}, { get(_, method) {
    if (method === "then") {
      return (resolve, reject) => Promise.resolve(replies.shift()).then(resolve, reject);
    }
    return (...args) => {
      if (method !== "abortSignal") call.push([method, ...args]);
      return chain;
    };
  } });
  return chain;
}
globalThis.__db = {
  from: (table) => request(["from", table]),
  rpc: (fn, args) => request(["rpc", fn, args]),
};
const sync = await import(process.argv[1]);

// Runs one queued entry's replay against `script` (the replies, in order).
async function run(kind, payload, script, op_id = "op-1") {
  calls = [];
  replies = [...script];
  const replay = sync.REPLAY?.[kind];
  if (!replay) return { missing: kind };
  const result = await replay({ op_id, kind, payload });
  return { result, calls, left: replies.length };
}
const rows = (data) => ({ data, error: null, status: 200 });
const refused = (code, message, extra = {}) =>
  ({ data: null, error: { code, message, details: null, hint: null, ...extra }, status: 400 });

const replays = {
  note: {
    rows: await run("note", { id: 10, from: null, to: "初版帯付きを探す" },
      [rows([{ id: 10, notes: "初版帯付きを探す" }])]),
    replayed: await run("note", { id: 10, from: "古い", to: "新しい" },
      [rows([]), rows([{ notes: "新しい" }])]),
    elsewhere: await run("note", { id: 10, from: "古い", to: "新しい" },
      [rows([]), rows([{ notes: "別の端末" }])]),
    // Cleared: blank text is sent, and compared, as null.
    cleared: await run("note", { id: 10, from: "古い", to: "  " },
      [rows([]), rows([{ notes: null }])]),
    gone: await run("note", { id: 10, from: "古い", to: null }, [rows([]), rows([])]),
  },
  rating: {
    rows: await run("rating",
      { doujinshi_id: 5, from: "指定なし", to: "成人向け（性）", label: "冬の本" },
      [rows([{ id: 5, 成人指定: "成人向け（性）" }])]),
    replayed: await run("rating",
      { doujinshi_id: 5, from: "指定なし", to: "成人向け（性）", label: "冬の本" },
      [rows([]), rows([{ 成人指定: "成人向け（性）" }])]),
    elsewhere: await run("rating",
      { doujinshi_id: 5, from: "指定なし", to: "成人向け（性）", label: "冬の本" },
      [rows([]), rows([{ 成人指定: "成人向け（暴力）" }])]),
  },
  pending: {
    decided: await run("pending_status", { copy_id: 30, to: "queued", label: "本" },
      [rows({ replayed: false })], "op-p"),
    // Loaded from Airtable (Review Focus 3): the status compare-and-set.
    loaded: await run("pending_status", { copy_id: 31, to: "want", label: "本" },
      [refused("55000", "copy 31 is not a discovery candidate"), rows([{ id: 31, status: "want" }])],
      "op-l"),
    loadedElsewhere: await run("pending_status", { copy_id: 31, to: "want", label: "本" },
      [refused("55000", "copy 31 is not a discovery candidate"), rows([]),
        rows([{ status: "shelved" }])]),
    moved: await run("pending_status", { copy_id: 32, to: "research", label: "本" },
      [refused("55000", "copy 32 is no longer pending",
        { hint: "handled_elsewhere", details: "want" })]),
    offline: await run("pending_status", { copy_id: 33, to: "want", label: "本" },
      [{ data: null, error: { message: "Load failed" }, status: 0 }]),
  },
};

// A fake transaction over the snapshot store: get answers on a later
// microtask, in the order asked, as IndexedDB does (test_shop_entry's).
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
const world = () => ({
  shop_copy: { rows: [{ 個別資料_id: 10, status: "want", notes: "古い" },
    { 個別資料_id: 11, status: "want", notes: "他" }] },
  doujinshi_purchase_list: { rows: [
    { 個別資料_id: 20, 同人誌_id: 5, status: "want", notes: null, 成人指定: "指定なし",
      informal_name: "All ages" },
    { 個別資料_id: 21, 同人誌_id: 5, status: "queued", notes: null, 成人指定: "指定なし",
      informal_name: "All ages" },
    { 個別資料_id: 22, 同人誌_id: 6, status: "want", notes: null, 成人指定: "指定なし",
      informal_name: "All ages" },
    { 個別資料_id: 23, 同人誌_id: 7, status: "pending", notes: null, 成人指定: "指定なし",
      informal_name: "All ages" }] },
  shop_pending_copy: { rows: [{ 個別資料_id: 30, status: "pending", notes: "帯付き",
    体現形_id: 3, 著作の優先タイトル: "本", isbn: "9784000000000", シリーズ: "冬のシリーズ",
    term_ids: [7], series_ids: [4] }] },
  同人誌_一覧: { rows: [
    { 同人誌_id: 5, 成人指定: "指定なし", informal_name: "All ages", 成人指定_未確認: true },
    { 同人誌_id: 6, 成人指定: "指定なし", informal_name: "All ages", 成人指定_未確認: true }] },
});
const noteBook = world();
sync.REAPPLY.note?.(fakeTx(noteBook), { id: 10, from: "古い", to: "新しい" });
const notePending = world();
sync.REAPPLY.note?.(fakeTx(notePending), { id: 30, from: null, to: "帯" });
const noteCleared = world();
sync.setLocalNote?.(fakeTx(noteCleared), 10, " \n ");
const rated = world();
sync.REAPPLY.rating?.(fakeTx(rated), { doujinshi_id: 5, from: "指定なし", to: "成人向け（性）" },
  { meta: { informal: "R-18" } });
const decided = world();
sync.REAPPLY.pending_status?.(fakeTx(decided), { copy_id: 30, to: "want" },
  { meta: { row: decided.shop_pending_copy.rows[0] } });
// A pending 同人誌 decided from the market list: meta.row is its
// doujinshi_purchase_list row, and shop_copy (books only) must not gain it.
const decidedDoujinshi = world();
sync.REAPPLY.pending_status?.(fakeTx(decidedDoujinshi), { copy_id: 23, to: "want" },
  { meta: { row: decidedDoujinshi.doujinshi_purchase_list.rows[3] } });
await settle();
const reapplied = {
  exports: { setLocalNote: typeof sync.setLocalNote, setLocalRating: typeof sync.setLocalRating },
  noteBook: noteBook.shop_copy.rows,
  notePending: notePending.shop_pending_copy.rows[0].notes,
  noteCleared: noteCleared.shop_copy.rows[0].notes,
  rated: { wanted: rated.doujinshi_purchase_list.rows, list: rated.同人誌_一覧.rows },
  decided: { copy: decided.shop_copy.rows.find((r) => r.個別資料_id === 30) ?? null,
    pending: decided.shop_pending_copy.rows },
  decidedDoujinshi: { copy: decidedDoujinshi.shop_copy.rows, before: world().shop_copy.rows,
    wanted: decidedDoujinshi.doujinshi_purchase_list.rows[3].status },
};

const settledOf = (kind, payload, snapshot) => sync.SETTLED[kind]?.(payload, snapshot) ?? null;
const settled = {
  noteYes: settledOf("note", { id: 10, to: "新しい" },
    { shop_copy: [{ 個別資料_id: 10, notes: "新しい" }] }),
  notePending: settledOf("note", { id: 30, to: "帯" },
    { shop_pending_copy: [{ 個別資料_id: 30, notes: "帯" }] }),
  noteCleared: settledOf("note", { id: 10, to: null },
    { shop_copy: [{ 個別資料_id: 10, notes: null }] }),
  noteNo: settledOf("note", { id: 10, to: "新しい" },
    { shop_copy: [{ 個別資料_id: 10, notes: "別" }] }),
  noteAbsent: settledOf("note", { id: 10, to: null }, {}),
  ratingYes: settledOf("rating", { doujinshi_id: 5, to: "成人向け（性）" },
    { 同人誌_一覧: [{ 同人誌_id: 5, 成人指定: "成人向け（性）", 成人指定_未確認: false }] }),
  ratingNo: settledOf("rating", { doujinshi_id: 5, to: "成人向け（性）" },
    { 同人誌_一覧: [{ 同人誌_id: 5, 成人指定: "指定なし", 成人指定_未確認: false }] }),
  pendingYes: settledOf("pending_status", { copy_id: 30, to: "want" },
    { shop_copy: [{ 個別資料_id: 30, status: "want" }] }),
  pendingNo: settledOf("pending_status", { copy_id: 30, to: "want" },
    { shop_pending_copy: [{ 個別資料_id: 30, status: "pending" }] }),
};

// How 要確認 names a refused compare-and-set (app.js attentionText, through
// i18n.js changeText), in both languages.
const i18n = await import(new URL("i18n.js", `file://${process.argv[1]}`).href);
const changes = {};
for (const lang of ["ja", "en"]) {
  i18n.setLang(lang);
  changes[lang] = {
    note: i18n.changeText("note", { from: null, to: "初版帯付き", actual: "別" }),
    rating: i18n.changeText("rating", { from: "指定なし", to: "成人向け（性）", actual: null }),
    status: i18n.changeText("status", { from: "want", to: "queued", actual: "purchased" }),
  };
}

console.log(JSON.stringify({ replays, reapplied, settled, changes }));
"""


@pytest.fixture(scope="module")
def answers():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(SYNC_JS)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


DONE = {"outcome": "done"}


def test_note_replay(answers):
    r = answers["replays"]["note"]
    # Rows back: done, with no reread. From null filters with IS NULL.
    assert r["rows"]["result"] == DONE
    assert r["rows"]["calls"] == [
        [
            ["from", "個別資料"],
            ["update", {"notes": "初版帯付きを探す"}],
            ["eq", "id", 10],
            ["is", "notes", None],
            ["select", "id,notes"],
        ]
    ]
    # Replayed twice (Review Focus 2): the reread finds `to`, so done.
    assert r["replayed"]["result"] == DONE
    assert r["replayed"]["calls"][0][3] == ["eq", "notes", "古い"]
    assert r["replayed"]["calls"][1][:3] == [
        ["from", "個別資料"],
        ["select", "notes"],
        ["eq", "id", 10],
    ]
    assert r["replayed"]["left"] == 0
    # A status changed elsewhere: attention, and nothing overwritten.
    assert r["elsewhere"]["result"] == {
        "outcome": "attention",
        "reason": {"from": "古い", "to": "新しい", "actual": "別の端末"},
    }
    # Blank is null, in the write and in the comparison.
    assert r["cleared"]["calls"][0][1] == ["update", {"notes": None}]
    assert r["cleared"]["result"] == DONE
    # A copy the reread can't find isn't "now null".
    assert r["gone"]["result"]["outcome"] == "attention"


def test_rating_replay(answers):
    r = answers["replays"]["rating"]
    assert r["rows"]["result"] == DONE
    assert r["rows"]["calls"] == [
        [
            ["from", "同人誌"],
            ["update", {"成人指定": "成人向け（性）"}],
            ["eq", "id", 5],
            ["eq", "成人指定", "指定なし"],
            ["select", "id,成人指定"],
        ]
    ]
    assert r["replayed"]["result"] == DONE
    assert r["replayed"]["calls"][1][:3] == [
        ["from", "同人誌"],
        ["select", "成人指定"],
        ["eq", "id", 5],
    ]
    assert r["elsewhere"]["result"] == {
        "outcome": "attention",
        "reason": {
            "from": "指定なし",
            "to": "成人向け（性）",
            "actual": "成人向け（暴力）",
        },
    }


def test_pending_status_replay(answers):
    r = answers["replays"]["pending"]
    # A discovered copy: the 新刊 decision, idempotent by op_id.
    assert r["decided"]["result"] == DONE
    assert r["decided"]["calls"] == [
        [
            [
                "rpc",
                "decide_candidate",
                {"op_id": "op-p", "copy_id": 30, "decision": "queued"},
            ]
        ]
    ]
    # Loaded from Airtable (Review Focus 3): the status write from pending.
    assert r["loaded"]["result"] == DONE
    assert r["loaded"]["calls"][1] == [
        ["from", "個別資料"],
        ["update", {"status": "want"}],
        ["eq", "id", 31],
        ["eq", "status", "pending"],
        ["select", "id,status"],
    ]
    assert r["loadedElsewhere"]["result"] == {
        "outcome": "attention",
        "reason": {"from": "pending", "to": "want", "actual": "shelved"},
    }
    # Decided elsewhere: attention, as triage's refusal.
    moved = r["moved"]["result"]
    assert moved["outcome"] == "attention"
    assert moved["reason"]["hint"] == "handled_elsewhere"
    assert len(r["moved"]["calls"]) == 1
    # No answer: kept, and the pass stops.
    assert r["offline"]["result"]["outcome"] == "stop"


def test_local_applies(answers):
    a = answers["reapplied"]
    assert a["exports"] == {"setLocalNote": "function", "setLocalRating": "function"}
    assert a["noteBook"] == [
        {"個別資料_id": 10, "status": "want", "notes": "新しい"},
        {"個別資料_id": 11, "status": "want", "notes": "他"},
    ]
    assert a["notePending"] == "帯"  # D4b: shop_pending_copy too
    assert a["noteCleared"] is None
    # Every row of that 同人誌, and 同人誌_一覧 no longer unchecked.
    # The rating's label (informal_name, from the entry's meta) goes with it.
    assert [
        (row["成人指定"], row["informal_name"]) for row in a["rated"]["wanted"]
    ] == [
        ("成人向け（性）", "R-18"),
        ("成人向け（性）", "R-18"),
        ("指定なし", "All ages"),
        ("指定なし", "All ages"),
    ]
    assert a["rated"]["list"] == [
        {
            "同人誌_id": 5,
            "成人指定": "成人向け（性）",
            "informal_name": "R-18",
            "成人指定_未確認": False,
        },
        {
            "同人誌_id": 6,
            "成人指定": "指定なし",
            "informal_name": "All ages",
            "成人指定_未確認": True,
        },
    ]
    # As applyDecision for a kept decision: out of pending, into shop_copy.
    assert a["decided"]["pending"] == []
    assert a["decided"]["copy"]["status"] == "want"
    assert a["decided"]["copy"]["isbn"] == "9784000000000"
    # The pending row's own fields are kept, so the book stays in its
    # series and term filters until the decision is sent.
    assert a["decided"]["copy"]["シリーズ"] == "冬のシリーズ"
    assert a["decided"]["copy"]["term_ids"] == [7]
    assert a["decided"]["copy"]["series_ids"] == [4]
    assert a["decided"]["copy"]["notes"] == "帯付き"
    # A pending 同人誌 takes the status where it is, and never joins shop_copy.
    assert a["decidedDoujinshi"]["copy"] == a["decidedDoujinshi"]["before"]
    assert a["decidedDoujinshi"]["wanted"] == "want"


def test_settled(answers):
    s = answers["settled"]
    assert s == {
        "noteYes": True,
        "notePending": True,
        "noteCleared": True,
        "noteNo": False,
        "noteAbsent": False,
        "ratingYes": True,
        "ratingNo": False,
        "pendingYes": True,
        "pendingNo": False,
    }


def test_attention_change_text(answers):
    """A refused メモ or 成人指定 write names its field in 要確認, not a
    status (Task 1 review; app.js attentionText)."""
    c = answers["changes"]
    assert c["ja"] == {
        "note": {"change": "メモ：— → 初版帯付き", "actual": "別"},
        "rating": {"change": "成人指定：指定なし → 成人向け（性）", "actual": "—"},
        "status": {"change": "買いたい → 購入保留中", "actual": "購入済み"},
    }
    assert c["en"]["note"]["change"] == "Note: — → 初版帯付き"
    assert c["en"]["status"]["change"] == "Want → Queued"

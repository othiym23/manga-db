"""app/shop/adds.js's pure helpers for kept-add actions, run in bun with
cache.js, idb.js and sync.js stubbed (spec client/shopping-pwa: Kept adds ask
for the owner, A kept add is made from the book in the app, Unlinked 出版社
names ask for the owner; change kept-add-actions D12, D17, preflight F21,
F24). No DOM: the card's actions, warning lines and the form's checks are
read from the functions ownerNodes and the dialog draw from. One bun process
answers every case."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ADDS_JS = Path(__file__).resolve().parents[2] / "app" / "shop" / "adds.js"

# sync.js reaches auth.js (supabase-js, config.js) and cache.js IndexedDB:
# all three are swapped for stubs; enqueue records what it was given.
SCRIPT = r"""
Bun.plugin({ name: "stub", setup(build) {
  build.onLoad({ filter: /\/app\/shop\/sync\.js$/ }, () => ({ loader: "js",
    contents: "export const enqueue = async (kind, payload, apply, meta) => {" +
      " globalThis.__queued.push({ kind, payload, meta }); return 'op'; };" +
      "export const syncNow = () => {};" }));
  build.onLoad({ filter: /\/app\/shop\/cache\.js$/ }, () => ({ loader: "js",
    contents: "export const snapshot = async () => [];" }));
  build.onLoad({ filter: /\/app\/shop\/idb\.js$/ }, () => ({ loader: "js",
    contents: "export const all = async () => [];" }));
}});
globalThis.__queued = [];
const adds = await import(process.argv[1]);

const work = (id, title, 読み, followed, extra = {}) =>
  ({ 著作_id: id, title, 読み, followed, 出版社_id: 10 + id, edition_types: ["単行本"], ...extra });
const works = [
  work(1, "薬屋のひとりごと", "クスリヤノヒトリゴト", false),
  work(2, "ささやくように恋を唄う", "ササヤクヨウニコイヲウタウ", true),
  work(3, "やがて君になる", "ヤガテキミニナル", true),
  work(4, "ＳＰＹ×ＦＡＭＩＬＹ", "スパイファミリー", false),
  work(5, "スパイ教室", "スパイキョウシツ", false),
];
const ids = (list) => list.map((w) => w.著作_id);
const search = {
  // A query matching followed and unfollowed: the followed first, then by title.
  both: ids(adds.searchWorks(works, "や")),
  // No query: the followed only, by title.
  empty: ids(adds.searchWorks(works, "  ")),
  reading: ids(adds.searchWorks(works, "くすりや")),
  fullwidth: ids(adds.searchWorks(works, "spy ×")),
  katakanaReading: ids(adds.searchWorks(works, "スパイ")),
};

// The picker's list (review 8, Important 1): every followed 著作 with no
// query, however many; a typed query cut at the cap, with the rest counted.
const many = Array.from({ length: 45 }, (_, i) =>
  work(100 + i, `試験${String(i).padStart(2, "0")}`, null, true));
const cut = (list, query, cap) => {
  const { shown, more } = adds.workResults(list, query, cap);
  return [shown.length, more];
};
const results = {
  emptyAll: cut(many, "", 30),
  typedCut: cut(many, "試験", 30),
  typedFits: cut(many, "試験4", 30),
};

const runs = { edition_types: ["単行本", "新装版"] };
const offer = [adds.editionOffer(runs, "新装版"), adds.editionOffer(runs, "文庫版")];

const kept = (op, extra = {}) =>
  ({ op_id: op, state: "kept", reason: "not_found", detail: null, bought: false,
     action: null, offers: [], variant: null, warnings: [], ...extra });
const variant = (id, extra = {}) =>
  ({ id, name: `名前${id}`, suggested_publisher_id: null, suggested_name: null,
     waiting: false, ...extra });
const named = kept("b", { reason: "unknown_publisher", offers: ["link"],
                          variant: { id: 2, name: "名前2", suggested: null } });
const unconfirmed = kept("c", { reason: "ambiguous", detail: "work unconfirmed",
                                offers: ["make", "separate"],
                                variant: { id: 3, name: "名前3", suggested: null } });
const count = {
  // One kept not_found add, one variant no add names, and one variant a kept
  // add (that same add) names: the add and the unnamed variant.
  basic: adds.ownerCount([kept("a", { variant: { id: 2, name: "名前2", suggested: null } })],
                         [variant(1), variant(2)]),
  // A variant whose link is queued no longer waits on the owner.
  waiting: adds.ownerCount([kept("a")], [variant(1, { waiting: true })]),
  // F24: an add naming a variant without offering link leaves it listed.
  listed: adds.listedVariants([kept("a"), named, unconfirmed],
                              [variant(1), variant(2), variant(3)]).map((v) => v.id),
};

const kinds = (add) => adds.ownerActions(add).map((a) => a.kind);
const linkAdd = kept("d", { reason: "unknown_publisher", offers: ["link"],
  variant: { id: 7, name: "ＫＡＤＯＫＡＷＡ",
             suggested: { 出版社_id: 5, native_name: "角川書店" } } });
const actions = {
  link: adds.ownerActions(linkAdd),
  linkUnsuggested: kinds(named),
  makeSeparate: kinds(kept("e", { reason: "ambiguous", detail: "several works",
                                  offers: ["make", "separate"] })),
  nonJapanese: kinds(kept("f", { isbn: "9798000000000", offers: [] })),
  run: adds.ownerActions(kept("g", { reason: "ambiguous", detail: "edition 文庫版",
                                     offers: ["run"] })),
  boughtTitleOnly: kinds(kept("h", { reason: "title_only", bought: true, offers: [] })),
  choose: kinds(kept("i", { reason: "ambiguous", detail: "2 publishers", offers: ["choose"],
    publishers: [{ 出版社_id: 1, native_name: "甲" }, { 出版社_id: 2, native_name: "乙" }] })),
};

globalThis.__queued = [];
const make = { mode: "make", addOpId: "a", workId: 1, publisherId: 11, label: "本" };
const submit = {
  blank: await adds.submitSettle({ ...make, volume: " 　" }, () => {}),
  blankQueued: globalThis.__queued.length,
  noWork: adds.settleProblem({ ...make, workId: null, volume: "1" }),
  made: await adds.submitSettle({ ...make, volume: " ２ " }, () => {}),
  runEmpty: await adds.submitSettle(
    { mode: "run", addOpId: "g", workId: 3, editionType: "文庫版", volume: "", label: "本" },
    () => {}),
  createBlank: adds.settleProblem({ mode: "create", variantId: 7, nativeName: "新星社",
                                    englishName: " " }),
  queued: globalThis.__queued,
};

// `$` patterns in names reach the text as typed (review 8, Minor 3).
const dollar = {
  link: adds.ownerActions(kept("$", { reason: "unknown_publisher", offers: ["link"],
    variant: { id: 8, name: "名$'", suggested: { 出版社_id: 9, native_name: "甲$&乙" } } }))
    .find((a) => a.kind === "link").text,
  warning: adds.warningLines({ ...kept("$"), state: "added",
    warnings: [{ kind: "publisher_differs", detail: "x$&y$'z" }] })[0].text,
};

const warned = { ...kept("w"), state: "added", awaiting_ndl: true,
  warnings: [{ kind: "publisher_differs", detail: "the volume's 出版社 甲 kept; the form gave 乙" },
             { kind: "publisher_only_match", detail: "confirmed by the 出版社 甲 alone" }] };
const warnings = {
  two: adds.warningLines(warned),
  none: adds.warningLines({ ...warned, warnings: [] }),
  kept: adds.warningLines({ ...warned, state: "kept" }),
  count: [adds.ownerCount([kept("a"), warned], []), adds.ownerCount([kept("a")], [])],
};

// kept-add-new-work D5, D6: the 「新しい著作」 prefill, the 巻次 sent as
// its number, the form's checks in mode new, and the four 著作 labels.
const prefill = Object.fromEntries([
  ["glued", { title: "管狐のモナカ２" }],
  ["spaced", { title: "試験 3" }],
  ["dai", { title: "試験 第3巻" }],
  ["subtitle", { title: "試験 : 副題" }],
  ["decimal", { title: "試験 2.5" }],
  ["none", { title: "試験" }],
  ["leading", { title: "新版試験 2" }],
  ["mid", { title: "試験 新版 2" }],
  ["midWords", { title: "試験 新版 続き" }],
  ["wide", { title: "ＳＰＹ×ＦＡＭＩＬＹ　第２巻" }],
  ["noFound", null],
].map(([k, found]) => [k, adds.newWorkPrefill(found)]));
const volumes = ["02", "第２巻", "(2)", "2.5", "別巻", "00", " ２ ", "上", "第 2 巻", "第　２　巻", "( 2 )"]
  .map((v) => adds.normalizeVolume(v));
globalThis.__queued = [];
const fresh = { mode: "new", addOpId: "n", title: "　管狐のモナカＡ ", volume: "２", label: "本" };
const newWork = {
  blankTitle: await adds.submitSettle({ ...fresh, title: " 　" }, () => {}),
  blankVolume: adds.settleProblem({ ...fresh, volume: "" }),
  sent: await adds.submitSettle(fresh, () => {}),
  queued: globalThis.__queued,
  actions: [kinds(kept("n", { reason: "ambiguous", detail: "volume unclear",
                              offers: ["make", "new"] })),
            kinds(kept("o", { reason: "ambiguous", detail: "volume unclear",
                              offers: ["new"] }))],
};
const { LABELS } = await import(process.argv[1].replace(/adds\.js$/, "i18n.js"));
const labels = Object.fromEntries(["ja", "en"].map((lang) => [lang,
  ["separateWork", "confirmSeparate", "workSearch", "workNeeded", "newWork", "title",
   "titleNeeded", "chooseExistingWork"].map((k) => LABELS[lang][k])]));

// triage-layout D3: which section of 新刊 lists an add, with now fixed.
const now = new Date("2026-12-22T12:00:00Z");
const ago = (days) => new Date(now.getTime() - days * 86400000).toISOString();
const settled = (state, days, extra = {}) =>
  ({ ...kept("s"), state, reason: null, settled_at: days == null ? null : ago(days), ...extra });
const section = Object.fromEntries([
  ["added6", settled("added", 6)],
  ["added8", settled("added", 8)],
  ["added8Warned", settled("added", 8, { warnings: [{ kind: "publisher_differs", detail: "x" }] })],
  ["withdrawn8", settled("withdrawn", 8)],
  ["tracked8", settled("kept", 8, { reason: "already_tracked" })],
  ["tracked6", settled("kept", 6, { reason: "already_tracked" })],
  ["addedNoSettled", settled("added", null)],
  ["queued30", { ...settled("queued", null), created_at: ago(30) }],
  ["keptNotFound", kept("k")],
  ["keptRetrying", kept("k", { action: "retry" })],
].map(([k, add]) => [k, adds.addSection(add, now)]));

console.log(JSON.stringify({ search, results, offer, count, actions, submit, warnings, dollar,
                             prefill, volumes, newWork, labels, section,
                             settledDays: adds.SETTLED_DAYS }));
"""


@pytest.fixture(scope="module")
def answers():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(ADDS_JS)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_search_followed_first(answers):
    # Followed 著作 first, then the rest, each by title; with no query, only
    # the followed are offered (spec "Followed series first, 出版社 prefilled").
    assert answers["search"]["both"] == [2, 3, 1]
    assert answers["search"]["empty"] == [2, 3]


def test_work_results_cut_only_a_typed_query(answers):
    # With no query, all 45 followed 著作 are listed; a typed query shows 30
    # and counts the 15 more (「他N件」).
    assert answers["results"]["emptyAll"] == [45, 0]
    assert answers["results"]["typedCut"] == [30, 15]
    assert answers["results"]["typedFits"] == [5, 0]


def test_dollar_patterns_kept(answers):
    assert answers["dollar"]["link"] == "甲$&乙にリンク"
    assert "x$&y$'z" in answers["dollar"]["warning"]


def test_search_by_reading_and_fullwidth(answers):
    # 読み in hiragana finds the katakana reading; a half-width, spaced query
    # finds the full-width title (spec "A 著作 found by title").
    assert answers["search"]["reading"] == [1]
    assert answers["search"]["fullwidth"] == [4]
    # Both スパイ titles, by title (ＳＰＹ sorts before スパイ教室).
    assert sorted(answers["search"]["katakanaReading"]) == [4, 5]


def test_edition_offer_existing_and_new(answers):
    assert answers["offer"] == ["existing", "new"]


def test_owner_count_variants_not_named(answers):
    assert answers["count"]["basic"] == 2
    assert answers["count"]["waiting"] == 1
    # F24: listed, every unlinked variant not named by an add offering link.
    assert answers["count"]["listed"] == [1, 3]


def test_owner_nodes_from_offers(answers):
    link = answers["actions"]["link"]
    assert [a["kind"] for a in link] == ["variant", "link", "pick", "retry", "withdraw"]
    assert link[0]["text"] == "ＫＡＤＯＫＡＷＡ"
    assert link[1]["publisherId"] == 5 and "角川書店" in link[1]["text"]
    assert answers["actions"]["linkUnsuggested"] == [
        "variant",
        "pick",
        "retry",
        "withdraw",
    ]
    assert answers["actions"]["makeSeparate"] == [
        "make",
        "separate",
        "retry",
        "withdraw",
    ]
    # spec "No making from the book for a non-Japanese ISBN"
    assert answers["actions"]["nonJapanese"] == ["retry", "withdraw"]
    run = answers["actions"]["run"]
    assert [a["kind"] for a in run] == ["run", "retry", "withdraw"]
    assert run[0]["editionType"] == "文庫版"
    assert answers["actions"]["boughtTitleOnly"] == []
    assert answers["actions"]["choose"] == [
        "publisher",
        "publisher",
        "retry",
        "withdraw",
    ]


def test_empty_volume_blocked(answers):
    submit = answers["submit"]
    assert submit["blank"] == "volumeNeeded"
    assert submit["blankQueued"] == 0
    assert submit["noWork"] == "workNeeded"
    assert submit["createBlank"] == "namesNeeded"
    assert submit["made"] is None and submit["runEmpty"] is None
    # The 巻次 is sent NFKC-normalized and trimmed; an empty run 巻次 as null.
    assert [(q["kind"], q["payload"]) for q in submit["queued"]] == [
        ("add_make", {"add_op_id": "a", "著作_id": 1, "巻次": "2", "出版社_id": 11}),
        (
            "add_run",
            {"add_op_id": "g", "著作_id": 3, "edition_type": "文庫版", "巻次": None},
        ),
    ]
    assert submit["queued"][0]["meta"] == {"label": "本"}


def test_warning_lines(answers):
    two = answers["warnings"]["two"]
    assert [w["kind"] for w in two] == ["publisher_differs", "publisher_only_match"]
    assert all(w["text"].startswith("注意") for w in two)
    assert "甲" in two[0]["text"]
    assert answers["warnings"]["none"] == []
    assert answers["warnings"]["kept"] == []
    count = answers["warnings"]["count"]
    assert count[0] == count[1] == 1


def test_new_work_prefill(answers):
    # kept-add-new-work D5 (spec client/shopping-pwa, "The glued number split
    # off", "No trailing number"): NFKC, the subtitle dropped, a trailing
    # number split off, glued or not.
    p = answers["prefill"]
    assert p["glued"] == {"title": "管狐のモナカ", "volume": "2"}
    assert p["spaced"] == {"title": "試験", "volume": "3"}
    assert p["dai"] == {"title": "試験", "volume": "3"}
    assert p["subtitle"] == {"title": "試験", "volume": ""}
    assert p["decimal"] == {"title": "試験", "volume": "2.5"}
    assert p["none"] == {"title": "試験", "volume": ""}
    # a leading or mid marker goes as the worker's _strip_marker drops it
    assert p["leading"] == {"title": "試験", "volume": "2"}
    assert p["mid"] == {"title": "試験", "volume": "2"}
    assert p["midWords"] == {"title": "試験 新版 続き", "volume": ""}
    assert p["wide"] == {"title": "ＳＰＹ×ＦＡＭＩＬＹ", "volume": "2"}  # widths kept
    assert p["noFound"] == {"title": "", "volume": ""}


def test_volume_sent_as_its_number(answers):
    # #394 (D6): a bare number in any dress is sent as the number; other
    # forms as typed, NFKC and trimmed.
    assert answers["volumes"] == [
        "2",
        "2",
        "2",
        "2.5",
        "別巻",
        "0",
        "2",
        "上",
        "2",
        "2",
        "2",
    ]


def test_new_work_form(answers):
    n = answers["newWork"]
    assert n["blankTitle"] == "titleNeeded"
    assert n["blankVolume"] == "volumeNeeded"
    assert n["sent"] is None
    assert [(q["kind"], q["payload"], q["meta"]) for q in n["queued"]] == [
        (
            "add_new",
            {"add_op_id": "n", "title": "管狐のモナカＡ", "巻次": "2"},
            {"label": "本"},
        )
    ]
    # 本から作成 opens the form for make or new (D2).
    assert n["actions"] == [
        ["make", "retry", "withdraw"],
        ["make", "retry", "withdraw"],
    ]


def test_labels_say_chosaku(answers):
    # spec "The kept-add actions say 著作": ja 著作, en unchanged.
    assert answers["labels"]["ja"] == [
        "別の著作",
        "別の著作として追加しますか？",
        "著作を検索",
        "著作を選んでください",
        "新しい著作",
        "タイトル",
        "タイトルが必要です",
        "既存の著作から選ぶ",
    ]
    assert answers["labels"]["en"] == [
        "Separate work",
        "Add as a separate work?",
        "Search works",
        "Choose a work",
        "New work",
        "Title",
        "A title is needed",
        "Or choose an existing 著作",
    ]


def test_adds_listed_seven_days(answers):
    # A settled add leaves after 7 days (spec client/triage-page, "新刊 shows
    # its kinds apart"); an add kept as 登録済み settles too (owner, Gate 3).
    assert answers["settledDays"] == 7
    assert answers["section"] == {
        "added6": "adds",
        "added8": None,
        "added8Warned": "adds",
        "withdrawn8": None,
        "tracked8": None,
        "tracked6": "adds",
        "addedNoSettled": "adds",
        "queued30": "adds",
        "keptNotFound": "check",
        "keptRetrying": "adds",
    }

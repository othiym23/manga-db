"""app/shop/candidates.js, 新刊's pure rules, run in bun (change triage-layout
D5, D6, D7; spec client/triage-page: Candidates are grouped by 出版社 and
シリーズ, A work's candidates fold into one row, Candidates are ordered by
release date, Yuri candidates can come first). One bun process answers every
case."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

CANDIDATES_JS = Path(__file__).resolve().parents[2] / "app" / "shop" / "candidates.js"

SCRIPT = r"""
const c = await import(process.argv[1]);

let next = 1;
const row = (出版社, シリーズ_id, release_date, extra = {}) => ({
  個別資料_id: next++, 出版社, シリーズ_id, release_date,
  created_at: "2026-12-01T00:00:00Z", 著作_id: null, 巻次: "1", term_ids: [], ...extra });
const keys = (groups) => groups.map((g) => g.key);

// A: シリーズ 1 (newest 01-20, and 01-05), シリーズ 2 (01-10), no シリーズ
// (01-22); B: one, 01-25.
const world = [
  row("A", 1, "2027-01-20"), row("A", 1, "2027-01-05"), row("A", 2, "2027-01-10"),
  row("A", null, "2027-01-22"), row("B", null, "2027-01-25"),
];
const blocks = {
  newest: keys(c.orderCandidates(world, { newest: true, yuriFirst: false })),
  oldest: keys(c.orderCandidates(world, { newest: false, yuriFirst: false })),
  reversed: keys(c.orderCandidates([...world].reverse(), { newest: true, yuriFirst: false })),
  firstRows: c.orderCandidates(world, { newest: true, yuriFirst: false })
    .map((g) => g.rows.map((r) => r.release_date)),
};

// Two dated, two undated (created an hour apart).
const undated = [
  row("C", null, null, { created_at: "2026-12-01T01:00:00Z" }),
  row("C", null, "2027-02-01"),
  row("C", null, null, { created_at: "2026-12-01T02:00:00Z" }),
  row("C", null, "2027-03-01"),
];
const dates = (opts) => c.orderCandidates(undated, opts)[0].rows
  .map((r) => r.release_date ?? r.created_at.slice(11, 13));
const noDate = { newest: dates({ newest: true }), oldest: dates({ newest: false }) };

// A's シリーズ 1 carries 百合 (term 7).
const yuriWorld = world.map((r) =>
  r.出版社 === "A" && r.シリーズ_id === 1 ? { ...r, term_ids: [7] } : r);
const yuriIds = new Set([7]);
const yuri = {
  newest: keys(c.orderCandidates(yuriWorld, { newest: true, yuriFirst: true, yuriIds })),
  oldest: keys(c.orderCandidates(yuriWorld, { newest: false, yuriFirst: true, yuriIds })),
  off: keys(c.orderCandidates(yuriWorld, { newest: true, yuriFirst: false, yuriIds })),
  isYuri: [c.isYuri(yuriWorld[0], yuriIds), c.isYuri(world[4], yuriIds), c.isYuri({}, yuriIds)],
};

// Same date and 出版社: created_at descending, then id descending.
const tied = [
  { ...row("D", null, "2027-01-01"), 個別資料_id: 900, created_at: "2026-12-02T00:00:00Z" },
  { ...row("D", null, "2027-01-01"), 個別資料_id: 901, created_at: "2026-12-01T00:00:00Z" },
  { ...row("D", null, "2027-01-01"), 個別資料_id: 902, created_at: "2026-12-02T00:00:00Z" },
];
const ids = (list) => c.orderCandidates(list, { newest: true })[0].rows.map((r) => r.個別資料_id);
const ties = { forward: ids(tied), reversed: ids([...tied].reverse()) };

// 41 of 著作 1 (shuffled), 2 of 著作 2, one with no 著作; 著作 1's are newer.
const long = Array.from({ length: 41 }, (_, i) =>
  row("E", 5, `2027-02-${String((i % 28) + 1).padStart(2, "0")}`,
      { 著作_id: 1, 巻次: String(i + 1), release_date: `2027-0${i < 20 ? 3 : 4}-${String((i % 20) + 1).padStart(2, "0")}` }));
for (let i = long.length - 1; i > 0; i--) {
  const j = (i * 7) % (i + 1);
  [long[i], long[j]] = [long[j], long[i]];
}
const short = [row("E", 5, "2027-01-02", { 著作_id: 2 }), row("E", 5, "2027-01-03", { 著作_id: 2 })];
const loose = [1, 2, 3].map((d) => row("E", 6, `2027-01-0${d}`));
const items = c.foldGroup(c.orderCandidates([...short, ...long], { newest: true })[0].rows);
const fold = {
  kinds: items.map((i) => (i.kind === "fold" ? `fold:${i.workId}:${i.rows.length}` : "card")),
  range: c.volumeRange(items[0].rows ?? []),
  loose: c.foldGroup(loose).map((i) => i.kind),
  // Folded when 新刊 was shown: two left still fold (fix round 1).
  kept: c.foldGroup(short, new Set([2])).map((i) => (i.kind === "fold" ? `fold:${i.rows.length}` : "card")),
};

const range = [
  c.volumeRange([{ 巻次: "25.10" }, { 巻次: "25.2" }, { 巻次: "3" }, { 巻次: "100" }]),
  c.volumeRange([{ 巻次: "25.10" }, { 巻次: "25.2" }]),
];

const label = (d) => [c.releaseLabel(d, "ja"), c.releaseLabel(d, "en")];
const release = {
  next: label("2027-01-17"),
  later: label("2028-03-01"),
  past: label("2025-12-01"),
  none: label(null),
};

// An old snapshot (D8): none of the new columns.
const bare = [
  { 個別資料_id: 1, 出版社: "F", release_date: "2027-01-01", created_at: "2026-12-01T00:00:00Z", 巻次: "1" },
  { 個別資料_id: 2, 出版社: "F", release_date: null, created_at: "2026-12-01T00:00:00Z", 巻次: "2" },
  { 個別資料_id: 3, 出版社: "F", release_date: "2027-01-02", created_at: "2026-12-01T00:00:00Z", 巻次: "3" },
  { 個別資料_id: 4, 出版社: "G", release_date: "2027-01-02", created_at: "2026-12-01T00:00:00Z", 巻次: "1" },
];
const bareGroups = c.orderCandidates(bare, { yuriIds });
const old = {
  keys: keys(bareGroups),
  items: bareGroups.map((g) => c.foldGroup(g.rows).map((i) => i.kind)),
};

console.log(JSON.stringify({ blocks, noDate, yuri, ties, fold, range, release, old,
                             foldMin: c.FOLD_MIN }));
"""


@pytest.fixture(scope="module")
def answers():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(CANDIDATES_JS)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_order_blocks_and_groups(answers):
    # Two シリーズ of one 出版社; Blocks by their first candidate; Oldest first.
    blocks = answers["blocks"]
    assert blocks["newest"] == ["B|null", "A|1", "A|2", "A|null"]
    assert blocks["reversed"] == blocks["newest"]
    assert blocks["firstRows"][1] == ["2027-01-20", "2027-01-05"]
    # Oldest first: A's block first (01-05), its no-シリーズ group still last.
    assert blocks["oldest"] == ["A|1", "A|2", "A|null", "B|null"]


def test_no_date_last(answers):
    # Undated after the dated, in both orders, newest-created first.
    assert answers["noDate"]["newest"] == ["2027-03-01", "2027-02-01", "02", "01"]
    assert answers["noDate"]["oldest"] == ["2027-02-01", "2027-03-01", "02", "01"]


def test_yuri_first(answers):
    # A yuri シリーズ comes first (in both orders); One 出版社 in both passes;
    # Unchecked.
    yuri = answers["yuri"]
    assert yuri["newest"] == ["A|1", "B|null", "A|2", "A|null"]
    assert yuri["oldest"] == ["A|1", "A|2", "A|null", "B|null"]
    assert yuri["off"] == answers["blocks"]["newest"]
    assert yuri["isYuri"] == [True, False, False]


def test_order_ties_are_stable(answers):
    assert answers["ties"]["forward"] == [902, 900, 901]
    assert answers["ties"]["reversed"] == [902, 900, 901]


def test_fold_three_or_more(answers):
    # A long series folds (placed where its newest row was); A short run
    # doesn't fold; no 著作 never folds.
    assert answers["foldMin"] == 3
    assert answers["fold"]["kinds"] == ["fold:1:41", "card", "card"]
    assert answers["fold"]["range"] == {"first": "1", "last": "41"}
    assert answers["fold"]["loose"] == ["card", "card", "card"]
    assert answers["fold"]["kept"] == ["fold:2"]


def test_volume_range_natural(answers):
    assert answers["range"] == [
        {"first": "3", "last": "100"},
        {"first": "25.2", "last": "25.10"},
    ]


def test_release_label(answers):
    r = answers["release"]
    # Always with the year (ipad-triage-split, Gate 4 answer).
    assert r["next"] == ["2027年1月17日", "Jan 17, 2027"]
    assert r["later"] == ["2028年3月1日", "Mar 1, 2028"]
    assert r["past"] == ["2025年12月1日", "Dec 1, 2025"]
    assert r["none"] == [None, None]


def test_rows_without_new_columns(answers):
    # D8: a snapshot from before the deploy groups by 出版社 alone, no folds.
    # F's and G's newest tie on date and created_at; G's has the higher id.
    assert answers["old"]["keys"] == ["G|null", "F|null"]
    assert answers["old"]["items"] == [["card"], ["card", "card", "card"]]

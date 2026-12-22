// 新刊's pure rules for candidates (change triage-layout D5, D6, D7; spec
// client/triage-page: Candidates are grouped by 出版社 and シリーズ, A work's
// candidates fold into one row, Candidates are ordered by release date, Yuri
// candidates can come first). No DOM and no imports: triage.js draws from
// these. Every new column is read with a default, so a snapshot from before
// the deploy (D8) orders and groups by 出版社 alone.

// A 著作 with this many candidates in one group folds into one row (owner,
// Gate 1).
export const FOLD_MIN = 3;

const byText = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

// The release order: dated before undated; dated by release_date, newest or
// oldest first; then newest discovered first (created_at, then 個別資料_id,
// both descending), so ties never shuffle between loads.
export function compareRelease(newest) {
  return (a, b) => {
    const da = a.release_date ?? null;
    const db = b.release_date ?? null;
    if ((da === null) !== (db === null)) return da === null ? 1 : -1;
    if (da !== null && da !== db) return newest ? byText(db, da) : byText(da, db);
    return byText(b.created_at ?? "", a.created_at ?? "") || b.個別資料_id - a.個別資料_id;
  };
}

// Whether a candidate carries one of `yuriIds` among its effective terms.
export function isYuri(row, yuriIds) {
  return (row.term_ids ?? []).some((id) => yuriIds.has(id));
}

// D5's rule over `groups` (each with its rows already in order): 出版社
// blocks by their first candidate, and inside a block the シリーズ groups by
// their first candidate, the no-シリーズ group last.
function onePass(groups, compare) {
  const blocks = new Map();
  for (const group of groups) {
    if (!blocks.has(group.publisher)) blocks.set(group.publisher, []);
    blocks.get(group.publisher).push(group);
  }
  const first = (block) => block.map((g) => g.rows[0]).sort(compare)[0];
  return [...blocks.values()]
    .map((block) =>
      block.sort(
        (a, b) =>
          Number(a.seriesId === null) - Number(b.seriesId === null) ||
          compare(a.rows[0], b.rows[0]),
      ),
    )
    .sort((a, b) => compare(first(a), first(b)))
    .flat();
}

// The candidates as groups in display order, each {key, publisher, seriesId,
// series, rows}, keyed `出版社|シリーズ_id`. With `yuriFirst`, the rule runs
// over the groups holding a 百合 candidate, then over the rest.
export function orderCandidates(
  rows,
  { newest = true, yuriFirst = true, yuriIds = new Set() } = {},
) {
  const compare = compareRelease(newest);
  const groups = new Map();
  for (const row of rows) {
    const seriesId = row.シリーズ_id ?? null;
    const key = `${row.出版社}|${seriesId}`;
    if (!groups.has(key)) {
      groups.set(key, {
        key,
        publisher: row.出版社,
        seriesId,
        series: row.シリーズ ?? null,
        rows: [],
      });
    }
    groups.get(key).rows.push(row);
  }
  const all = [...groups.values()];
  for (const group of all) group.rows.sort(compare);
  if (!yuriFirst) return onePass(all, compare);
  const yuri = all.filter((g) => g.rows.some((row) => isYuri(row, yuriIds)));
  const rest = all.filter((g) => !yuri.includes(g));
  return [...onePass(yuri, compare), ...onePass(rest, compare)];
}

// A group's rows as items to draw: {kind: "card", row}, or, for a 著作 with
// FOLD_MIN or more rows, one {kind: "fold", workId, rows} where its first row
// was, its rows kept in order. Rows with no 著作_id never fold. A 著作 in
// `kept` (folded when 新刊 was shown) folds however few rows it has left.
export function foldGroup(rows, kept = new Set()) {
  const counts = new Map();
  for (const row of rows) {
    const work = row.著作_id ?? null;
    if (work !== null) counts.set(work, (counts.get(work) ?? 0) + 1);
  }
  const items = [];
  const folds = new Map();
  for (const row of rows) {
    const work = row.著作_id ?? null;
    if (work === null || (counts.get(work) < FOLD_MIN && !kept.has(work))) {
      items.push({ kind: "card", row });
    } else if (folds.has(work)) {
      folds.get(work).rows.push(row);
    } else {
      const fold = { kind: "fold", workId: work, rows: [row] };
      folds.set(work, fold);
      items.push(fold);
    }
  }
  return items;
}

// The natural order of 巻次, as the database's natural_sort collation has it
// (25.2 before 25.10).
const volumeOrder = new Intl.Collator("ja", { numeric: true });

// The lowest and highest 巻次 of `rows`, in natural order.
export function volumeRange(rows) {
  const volumes = rows
    .map((row) => row.巻次)
    .filter((v) => v != null)
    .sort(volumeOrder.compare);
  return { first: volumes[0] ?? null, last: volumes.at(-1) ?? null };
}

// A release date (YYYY-MM-DD) as a card shows it: 「1月17日」 or "Jan 17", with
// the year when it is neither `today`'s year nor the next (D4). NULL for none.
export function releaseLabel(date, today, lang) {
  if (!date) return null;
  const [y, m, d] = date.split("-").map(Number);
  const year = today.getFullYear();
  const withYear = y !== year && y !== year + 1;
  if (lang === "en") {
    return new Intl.DateTimeFormat("en-US", {
      month: "short",
      day: "numeric",
      ...(withYear ? { year: "numeric" } : {}),
      timeZone: "UTC",
    }).format(new Date(Date.UTC(y, m - 1, d)));
  }
  return `${withYear ? `${y}年` : ""}${m}月${d}日`;
}

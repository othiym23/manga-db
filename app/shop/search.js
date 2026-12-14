// Title search (spec client/shopping-pwa: Search by title; design D8). It
// reads only what is on the device: the snapshot's listed copies (shop_copy)
// and owned volumes (isbn_holding), and the adds (adds.js). 同人誌 join the
// sources later (plan Task 14). Results are built with textContent only.
import { applyLabels } from "./i18n.js";

// The owned set, as the schema's is_owned() defines it (and scan.js).
const OWNED = new Set(["purchased", "shelved", "boxed", "stored", "superseded"]);

// NFKC, then lower case: full-width letters and digits match half-width
// ones, and case is ignored.
export const fold = (text) => String(text ?? "").normalize("NFKC").toLowerCase();

const collator = new Intl.Collator("ja", { numeric: true });
const byText = (a, b) => collator.compare(a ?? "", b ?? "");

// Results sort by title, then volume (巻次 in numeric order), then source and
// key, so equal titles always come out in one order.
function byResult(a, b) {
  return (
    byText(a.title, b.title) ||
    byText(a.volume, b.volume) ||
    byText(a.source, b.source) ||
    byText(String(a.key), String(b.key))
  );
}

// Match = {source: "copy" | "owned" | "add", key, title, volume, isbn,
// status, reason}. `status` is the copy's status, "owned", or the add's
// state (adds.js: unsent, queued, added, kept, refused); `reason` is a kept
// add's reason.
//
// sources: {copies: shop_copy rows, holdings: isbn_holding rows, adds: as
// adds.js knownAdds()}. A holding is a match only when one of its copies is
// owned: its listed copies are already among `copies`.
export function searchTitles(query, { copies = [], holdings = [], adds = [] }) {
  const wanted = fold(query).trim();
  if (wanted === "") return [];
  const hit = (title) => fold(title).includes(wanted);
  const matches = [];
  for (const row of copies) {
    if (!hit(row["著作の優先タイトル"])) continue;
    matches.push({
      source: "copy",
      key: row["個別資料_id"],
      title: row["著作の優先タイトル"],
      volume: row["巻次"] ?? null,
      isbn: row.isbn ?? null,
      status: row.status,
      reason: null,
    });
  }
  for (const row of holdings) {
    if (!hit(row["著作の優先タイトル"])) continue;
    if (!(row.item_statuses ?? []).some((status) => OWNED.has(status))) continue;
    matches.push({
      source: "owned",
      key: row["体現形_id"],
      title: row["著作の優先タイトル"],
      volume: row["巻次"] ?? null,
      isbn: row.isbn ?? null,
      status: "owned",
      reason: null,
    });
  }
  for (const add of adds) {
    if (!add.title || !hit(add.title)) continue;
    matches.push({
      source: "add",
      key: add.op_id,
      title: add.title,
      volume: null,
      isbn: add.isbn ?? null,
      status: add.state,
      reason: add.reason ?? null,
    });
  }
  return matches.sort(byResult);
}

// The label key for a match's status.
export function statusKey({ source, status }) {
  if (source === "owned") return "owned";
  if (source === "add") return `addState.${status}`;
  return `status.${status}`;
}

function line(className, text, key) {
  const p = document.createElement("p");
  p.className = className;
  if (key) p.dataset.i18n = key;
  else p.textContent = text;
  return p;
}

// One <li> per match: data-source, data-status, and the copy id, 体現形 id or
// op id; the title and volume, the ISBN when there is one, and the status.
export function renderResults(matches) {
  const items = matches.map((match) => {
    const li = document.createElement("li");
    li.dataset.source = match.source;
    li.dataset.status = match.status;
    if (match.source === "copy") li.dataset.copyId = String(match.key);
    if (match.source === "owned") li.dataset.manifestationId = String(match.key);
    if (match.source === "add") li.dataset.opId = match.key;
    const title = [match.title, match.volume].filter((part) => part).join(" ");
    li.append(line("title", title));
    if (match.isbn) li.append(line("isbn", match.isbn));
    li.append(line("status", null, statusKey(match)));
    if (match.reason) li.append(line("reason", null, `reason.${match.reason}`));
    applyLabels(li);
    return li;
  });
  return items;
}

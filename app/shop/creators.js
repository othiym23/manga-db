// A volume's creators on its card (spec client/shopping-pwa: Volume listings
// name their creators; change show-creators, design D3 and D4). The rows carry
// them as [{name, reading}] in display order (the view manifestation_creators),
// in the authority form 「姓, 名」. Built with textContent only.
import { applyLabels } from "./i18n.js";
import { kanaReading } from "./kana.js";

// How many a listing names before 「ほかN名」.
export const SHOWN = 3;

const JAPANESE = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u;

// A name as a book prints it: 「仲谷, 鳰」 is 仲谷鳰. One with no Japanese
// characters (「Smith, John」) stays as recorded.
export const shownName = (name) => (JAPANESE.test(name) ? name.replace(", ", "") : name);

// Its reading in JPRO's form, 「ナカタニ ニオ」, or null when it only repeats
// a kana name (くずしろ, クズシロ).
export function shownReading({ name, reading }) {
  if (!reading) return null;
  const bare = (text) => kanaReading(text).replace(/[\s,]/g, "");
  return bare(name) === bare(reading) ? null : reading.replace(", ", " ");
}

// The volumes (体現形 ids) whose 「ほかN名」 was tapped: a redraw after a sync
// keeps them open, until the app is next opened.
const opened = new Set();

// One creator, whole on a line where it fits, else broken before the reading
// (shop.css). 「、」 ends the part before it, so no line starts with it.
function creatorNode(creator, last) {
  const el = document.createElement("span");
  el.className = "creator";
  const reading = shownReading(creator);
  const parts = [["name", shownName(creator.name)]];
  if (reading) parts.push(["reading", `（${reading}）`]);
  if (!last) parts.at(-1)[1] += "、";
  for (const [className, text] of parts) {
    const part = document.createElement("span");
    part.className = className;
    part.textContent = text;
    el.append(part);
  }
  return el;
}

// The creator line of `row` (any row with `creators` and 体現形_id), or null
// when it has none, or comes from a snapshot or server older than the column.
// `all` names everyone (the editor's sheet, 新刊's detail pane); otherwise more
// than SHOWN are folded behind a button that opens the rest in place.
export function creatorLine(row, { all = false } = {}) {
  const creators = row?.creators ?? [];
  if (creators.length === 0) return null;
  const line = document.createElement("p");
  line.className = "creators";
  const draw = (list) =>
    line.replaceChildren(...list.map((one, i) => creatorNode(one, i === list.length - 1)));
  const id = row["体現形_id"];
  if (all || creators.length <= SHOWN || opened.has(id)) {
    draw(creators);
    return line;
  }
  draw(creators.slice(0, SHOWN));
  const more = document.createElement("button");
  more.type = "button";
  more.className = "more-creators";
  more.dataset.i18n = "moreCreators";
  more.dataset.n = String(creators.length - SHOWN);
  more.addEventListener("click", () => {
    if (id != null) opened.add(id);
    draw(creators);
    // The button is gone: the focus goes to what it opened.
    line.tabIndex = -1;
    line.focus({ preventScroll: true });
  });
  line.append(" ", more);
  applyLabels(line);
  return line;
}

// Puts `row`'s creator line on a card, after its title and edition.
export function addCreators(card, row, options) {
  const line = creatorLine(row, options);
  if (line) (card.querySelector(".edition") ?? card.querySelector(".title")).after(line);
}

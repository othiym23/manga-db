// The desk's 表紙 page (cover-attach D1, D2): the volumes with no main 書影,
// grouped 出版社 › シリーズ, narrowed by chips, each with its Amazon and
// publisher links and a field for an image's URL (attaching is Task 5).
// Signing in is the shop's own (/shop/auth.js): one origin, one session.
import { assuranceView, db, signIn, signOut, verifyCode } from "/shop/auth.js";
import { amazonCode, coverUrlOf, isPlaceholder } from "/shop/cover.js";
import { applyLabels, currentLang, setLang, t } from "../i18n.js";
import { amazonLink, GROUPS, groupOf, ordered, publisherLink } from "./rules.js";

const $ = (selector) => document.querySelector(selector);
const TITLE_KEY = "title.covers";
const CHIP_KEY = "desk.covers.chip";
// PostgREST answers at most this many rows a request (Supabase's max_rows).
const PAGE = 1000;

let rows = [];

// The groups whose chip is on: every one unless the owner chose otherwise.
function chosenGroups() {
  try {
    const kept = JSON.parse(localStorage.getItem(CHIP_KEY));
    if (Array.isArray(kept)) return GROUPS.filter((group) => kept.includes(group));
  } catch {
    // Unreadable: every chip on.
  }
  return [...GROUPS];
}

function keepGroups(groups) {
  try {
    localStorage.setItem(CHIP_KEY, JSON.stringify(groups));
  } catch {
    // Storage refused: the choice lasts for this page only.
  }
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

// 出版社 › シリーズ, or the 出版社 alone.
const placeOf = (row) =>
  row["シリーズ"] ? `${row["出版社"]} › ${row["シリーズ"]}` : row["出版社"];

// The thumbnail and its label (D2): Amazon's image by the ISBN's code; its
// 1×1 placeholder, a failed load or no code reads 「表紙なし」, any other
// image 「Amazonの仮表紙」.
function thumbnail(row, label) {
  const box = el("div", "thumb");
  const code = amazonCode(row.isbn);
  const decide = (key) => {
    label.dataset.i18n = key;
    label.textContent = t(key);
  };
  if (!code) {
    decide("noCover");
    return box;
  }
  const img = document.createElement("img");
  img.alt = "";
  img.setAttribute("loading", "lazy");
  img.setAttribute("decoding", "async");
  img.setAttribute("referrerpolicy", "no-referrer");
  img.addEventListener("load", () => {
    const none = isPlaceholder(img.naturalWidth, img.naturalHeight);
    img.hidden = none;
    decide(none ? "noCover" : "amazonStandIn");
  });
  img.addEventListener("error", () => {
    img.hidden = true;
    decide("noCover");
  });
  img.src = coverUrlOf(code);
  box.append(img);
  return box;
}

function link(className, key, href) {
  const a = el("a", className);
  a.dataset.i18n = key;
  a.textContent = t(key);
  a.href = href;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

function rowItem(row) {
  const li = el("li", "row");
  li.dataset.manifestationId = row["体現形_id"];
  li.dataset.groups = groupOf(row).join(" ");

  const label = el("span", "stand-in");
  const body = el("div", "body");
  const title = el("p", "title", row["著作の優先タイトル"]);
  if (row["巻次"]) title.append(" ", el("span", "volume", row["巻次"]));

  const groups = el("span", "groups");
  for (const group of groupOf(row)) {
    const tag = el("span", "group");
    tag.dataset.i18n = `group.${group}`;
    tag.textContent = t(`group.${group}`);
    groups.append(tag);
  }

  const links = el("p", "links");
  const amazon = amazonLink(row);
  if (amazon) links.append(link("amazon", "amazon", amazon));
  const publisher = publisherLink(row);
  if (publisher) links.append(link("publisher", "publisher", publisher));

  const field = el("input", "cover-url");
  field.type = "url";
  field.dataset.i18nPlaceholder = "coverUrl";
  field.placeholder = t("coverUrl");

  const meta = el("p", "meta");
  meta.append(groups, label);
  body.append(
    title,
    el("p", "where", placeOf(row)),
    el("p", "isbn", row.isbn ? `ISBN ${row.isbn}` : ""),
    meta,
    links,
    field,
  );
  li.append(thumbnail(row, label), body);
  return li;
}

// The rows in order, one section per 出版社 › シリーズ.
function renderList() {
  const list = $("#list");
  const sections = [];
  let current = null;
  for (const row of ordered(rows)) {
    const place = placeOf(row);
    if (current?.place !== place) {
      const section = el("section");
      section.append(el("h2", null, place), el("ul"));
      current = { place, section };
      sections.push(section);
    }
    current.section.querySelector("ul").append(rowItem(row));
  }
  list.replaceChildren(...sections);
}

// One chip per group with its count; a row shows while any of its groups'
// chips is on, under each (D2).
function renderChips() {
  const on = chosenGroups();
  const chips = $("#chips");
  chips.replaceChildren(
    ...GROUPS.map((group) => {
      const button = el("button");
      button.type = "button";
      button.dataset.group = group;
      button.setAttribute("aria-pressed", String(on.includes(group)));
      const name = el("span", "name");
      name.dataset.i18n = `group.${group}`;
      name.textContent = t(`group.${group}`);
      const count = rows.filter((row) => groupOf(row).includes(group)).length;
      button.append(name, " ", el("span", "count", String(count)));
      return button;
    }),
  );
}

function applyChips() {
  const on = chosenGroups();
  let shown = 0;
  for (const section of document.querySelectorAll("#list section")) {
    let any = false;
    for (const li of section.querySelectorAll("li.row")) {
      const visible = li.dataset.groups.split(" ").some((group) => on.includes(group));
      li.hidden = !visible;
      if (visible) {
        any = true;
        shown += 1;
      }
    }
    section.hidden = !any;
  }
  // Why nothing shows: no volume lacks a cover, every chip is off, or the
  // chips that are on hold none.
  const empty = $("#empty");
  empty.hidden = shown > 0;
  if (shown === 0) {
    const key = rows.length === 0 ? "empty" : on.length === 0 ? "noGroups" : "noneInGroups";
    empty.dataset.i18n = key;
    empty.textContent = t(key);
  }
}

$("#chips").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-group]");
  if (!button) return;
  const on = new Set(chosenGroups());
  if (on.has(button.dataset.group)) on.delete(button.dataset.group);
  else on.add(button.dataset.group);
  const groups = GROUPS.filter((group) => on.has(group));
  keepGroups(groups);
  button.setAttribute("aria-pressed", String(on.has(button.dataset.group)));
  applyChips();
});

// Every cover_gaps row, a page at a time in 体現形_id order. Returns the
// error of a refused page, or null.
async function load() {
  const all = [];
  for (let from = 0; ; from += PAGE) {
    const { data, error, status } = await db
      .from("cover_gaps")
      .select("*")
      .order("体現形_id")
      .range(from, from + PAGE - 1);
    if (error) return { error, status };
    all.push(...data);
    if (data.length < PAGE) break;
  }
  rows = all;
  return { error: null };
}

function showView(view) {
  $("#signin").hidden = view !== "signin";
  $("#otp").hidden = view !== "otp";
  $("#nofactor").hidden = view !== "nofactor";
  $("#app").hidden = view !== "app";
  $("#signout").hidden = view === "signin";
}

function status(key) {
  const line = $("#status");
  line.hidden = !key;
  if (key) {
    line.dataset.i18n = key;
    line.textContent = t(key);
  }
}

// The view the session calls for; the list only at aal2 (spec: Not signed
// in). The desk is online only (D1): with no network it shows that it could
// not load, never a cached list.
async function route() {
  const view = await assuranceView();
  if (view !== "app") {
    rows = [];
    $("#list").replaceChildren();
    showView(view);
    status(view === "offline" ? "loadFailed" : null);
    if (view === "otp") $("#otp input[name=code]").focus();
    return;
  }
  status("loading");
  const { error, status: code } = await load();
  if (error) {
    // A refused read may mean the session left aal2: show what it calls for.
    // Not the shop's leftAfterAuthError, which fires `shop:auth` for app.js.
    const now = code === 401 || code === 403 ? await assuranceView() : "app";
    if (now !== "app") showView(now);
    status(now === "app" || now === "offline" ? "loadFailed" : null);
    return;
  }
  status(null);
  showView("app");
  renderChips();
  renderList();
  applyChips();
}

function formError(form, error) {
  const line = form.querySelector(".error");
  line.textContent = !error ? "" : error.key ? t(error.key) : (error.message ?? String(error));
}

function whileBusy(form, run) {
  const button = form.querySelector("button[type=submit]");
  button.disabled = true;
  run().finally(() => {
    button.disabled = false;
  });
}

$("#signin").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  whileBusy(form, async () => {
    formError(form, null);
    const { error } = await signIn(form.email.value, form.password.value);
    if (error) {
      formError(form, error);
      return;
    }
    form.reset();
    await route();
  });
});

$("#otp").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  whileBusy(form, async () => {
    formError(form, null);
    const { error } = await verifyCode(form.code.value);
    if (error?.key === "noFactor") {
      showView("nofactor");
      return;
    }
    if (error) {
      formError(form, error);
      return;
    }
    form.reset();
    await route();
  });
});

$("#signout").addEventListener("click", async () => {
  await signOut();
  await route();
});

$("#lang").addEventListener("click", () => {
  setLang(currentLang() === "ja" ? "en" : "ja");
  applyLabels(document, TITLE_KEY);
});

applyLabels(document, TITLE_KEY);
route();

// The desk's 表紙 page (cover-attach D1, D2, D3, D4, D6, D7): the volumes
// with no main 書影, grouped 出版社 › シリーズ, narrowed by chips, each with
// its Amazon and publisher links and a field for an image's URL. A pasted or
// dropped URL is fetched (by the browser, else through the cover_fetch
// queue), checked, and its bytes stored unchanged as the main 書影.
// Signing in is the shop's own (/shop/auth.js): one origin, one session.
import { assuranceView, db, signIn, signOut, verifyCode } from "/shop/auth.js";
import { amazonCode, coverUrlOf, isPlaceholder } from "/shop/cover.js";
import { applyLabels, currentLang, setLang, t } from "../i18n.js";
import {
  amazonLink,
  bytesFromHex,
  GROUPS,
  groupOf,
  isSmall,
  larger,
  objectPath,
  ordered,
  publisherLink,
  sniff,
  urlFromDrop,
  urlFromPaste,
  withoutSizeCode,
} from "./rules.js";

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
  const attachBox = el("div", "attach");
  const message = el("p", "message");
  message.setAttribute("role", "status");
  message.hidden = true;
  const preview = el("div", "preview");
  preview.hidden = true;
  attachBox.append(message, preview);
  body.append(
    title,
    el("p", "where", placeOf(row)),
    el("p", "isbn", row.isbn ? `ISBN ${row.isbn}` : ""),
    meta,
    links,
    field,
    attachBox,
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

// ---- Attaching a cover (D3, D4, D6, D7).

// The fetcher's cap (D5), kept by the browser path too.
const MAX_BYTES = 10 * 1024 * 1024;
const POLL_MS = 500;
const POLL_LIMIT_MS = 30000;
const FORMAT = { "image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WebP" };

// Each row's attach in progress, by 体現形 id: {token, requests, chosen},
// `requests` mapping each URL sent to the queue to its cover_fetch id. A new
// paste on the row replaces it (its token no longer matches); the same URL
// again takes over its request (D4: a request the fetcher was slow to answer
// is kept, and pasting the URL again looks at it).
const attaching = new Map();

// The row's message line: a label key (and its params), or nothing.
function say(li, key, params = null) {
  const line = li.querySelector(".attach .message");
  line.hidden = !key;
  if (!key) return;
  line.dataset.i18n = key;
  if (params) line.dataset.i18nParams = JSON.stringify(params);
  else delete line.dataset.i18nParams;
  line.textContent = t(key, params);
}

// A labelled element: its text follows the language toggle.
function labelled(tag, className, key, params = null) {
  const node = el(tag, className, t(key, params));
  node.dataset.i18n = key;
  if (params) node.dataset.i18nParams = JSON.stringify(params);
  return node;
}

// A failure carried as its label: thrown by the fetches below, shown on the
// row.
class Refusal extends Error {
  constructor(key, params = null) {
    super(key);
    this.key = key;
    this.params = params;
  }
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// The browser's try (D3): the bytes, or a Refusal for an HTTP error from a
// host that allows CORS (the fetcher would get the same answer). A TypeError
// (CORS refused, or no network) propagates, sending the URL to the queue.
async function browserBytes(url) {
  const response = await fetch(url, {
    mode: "cors",
    credentials: "omit",
    referrerPolicy: "no-referrer",
    cache: "no-store",
  });
  if (!response.ok) throw new Refusal("refusal.not_found", { status: response.status });
  return new Uint8Array(await response.arrayBuffer());
}

// The fetcher's refusal, in words: an HTTP error with its status when it
// has one.
function queueRefusal(row) {
  if (row.refusal === "not_found" && row.http_status == null) {
    return new Refusal("refusal.not_found_bare");
  }
  return new Refusal(`refusal.${row.refusal}`, { status: row.http_status });
}

// The queue's try (D4): the job's request for this URL if it has one (the
// same URL pasted again) and it wasn't refused, else a new one; then its state, polled every 500 ms
// for up to 30 s, and the bytes, read once. `job.requests` holds the
// request's id, so saving or cancelling deletes it; on no answer the request
// is kept. Throws a Refusal for the fetcher's refusal or no answer.
async function queueBytes(id, url, job) {
  const current = () => job.token === attaching.get(id)?.token;
  let requestId = job.requests.get(url);
  if (requestId != null) {
    // A refused request is asked afresh (a timeout or network failure may
    // not recur); a done or waiting one is read.
    const { data: kept } = await db
      .from("cover_fetch")
      .select("state")
      .eq("id", requestId)
      .maybeSingle();
    if (!kept || kept.state === "refused") {
      await db.from("cover_fetch").delete().eq("id", requestId);
      job.requests.delete(url);
      requestId = null;
    }
  }
  if (requestId == null) {
    const { data, error } = await db
      .from("cover_fetch")
      .insert({ 体現形_id: id, url })
      .select("id")
      .single();
    if (error) throw new Refusal("refusal.network");
    if (!current()) {
      // Replaced while inserting: no job will ever delete it.
      await db.from("cover_fetch").delete().eq("id", data.id);
      throw new Refusal(null);
    }
    requestId = data.id;
    job.requests.set(url, requestId);
  }
  const until = Date.now() + POLL_LIMIT_MS;
  for (;;) {
    if (!current()) throw new Refusal(null);
    const { data: row } = await db
      .from("cover_fetch")
      .select("state,refusal,http_status")
      .eq("id", requestId)
      .maybeSingle();
    if (row?.state === "refused") throw queueRefusal(row);
    if (row?.state === "done") break;
    if (Date.now() >= until) throw new Refusal("noAnswer");
    await sleep(POLL_MS);
  }
  if (!current()) throw new Refusal(null);
  // Read once, as PostgREST's hex JSON: v14 refuses application/octet-stream
  // for a table's bytea column (PGRST107), which D4 assumed it would send raw.
  const { data: answer, error: readError } = await db
    .from("cover_fetch")
    .select("bytes")
    .eq("id", requestId)
    .single();
  const bytes = readError ? null : bytesFromHex(answer?.bytes);
  if (!bytes) throw new Refusal("refusal.network");
  return bytes;
}

// One URL's image, checked (D3, D6): {url, bytes, mime, w, h, via}. The
// browser first; a TypeError sends it to the queue.
async function fetched(id, url, job) {
  let bytes;
  let via = "viaBrowser";
  try {
    bytes = await browserBytes(url);
  } catch (error) {
    if (!(error instanceof TypeError)) throw error;
    via = "viaServer";
    bytes = await queueBytes(id, url, job);
  }
  if (bytes.length > MAX_BYTES) throw new Refusal("refusal.too_large");
  const mime = sniff(bytes);
  if (!mime) throw new Refusal("refusal.not_image");
  // Decoded only to learn its size; never drawn back out (D3).
  let bitmap;
  try {
    bitmap = await createImageBitmap(new Blob([bytes], { type: mime }));
  } catch {
    throw new Refusal("unreadable");
  }
  const size = { w: bitmap.width, h: bitmap.height };
  bitmap.close?.();
  return { url, bytes, mime, via, ...size };
}

const kilobytes = (n) => `${Math.max(1, Math.round(n / 1024)).toLocaleString()} KB`;

// The preview (D6): the image, its format, file size and pixel size, how it
// came, a small-image warning, and 保存 / やめる.
function showPreview(li, image, stripped) {
  const preview = li.querySelector(".preview");
  const picture = document.createElement("img");
  picture.alt = "";
  picture.src = URL.createObjectURL(new Blob([image.bytes], { type: image.mime }));
  const info = el(
    "p",
    "info",
    `${FORMAT[image.mime]} · ${kilobytes(image.bytes.length)} · ${image.w}×${image.h}`,
  );
  const save = labelled("button", "save primary", "save");
  save.type = "button";
  const cancel = labelled("button", "cancel", "cancel");
  cancel.type = "button";
  const actions = el("p", "actions");
  actions.append(save, cancel);
  const notes = [labelled("p", "via", image.via)];
  if (stripped) {
    notes.push(labelled("p", "stripped", "stripped", { size: `${image.w}×${image.h}` }));
  }
  if (isSmall(image)) notes.push(labelled("p", "small", "smallImage"));
  for (const old of preview.querySelectorAll("img")) URL.revokeObjectURL(old.src);
  preview.replaceChildren(picture, info, ...notes, actions);
  preview.hidden = false;
}

function clearPreview(li) {
  const preview = li.querySelector(".preview");
  for (const old of preview.querySelectorAll("img")) URL.revokeObjectURL(old.src);
  preview.replaceChildren();
  preview.hidden = true;
}

// Deletes the job's cover_fetch rows; a failure leaves them to the fetcher's
// one-day clean-up.
async function dropRequests(requests) {
  const ids = [...requests.values()];
  if (ids.length === 0) return;
  await db.from("cover_fetch").delete().in("id", ids);
}

// Fetches and checks a URL for the row, and shows the preview or why not.
// For an Amazon image with a size code, the URL without it is fetched too,
// and the larger is offered; a tie offers the pasted one (D6).
async function attachUrl(li, url) {
  const id = Number(li.dataset.manifestationId);
  const bare = withoutSizeCode(url);
  // The earlier job's requests for these URLs carry over; the rest go.
  const kept = new Map();
  const before = attaching.get(id)?.requests ?? new Map();
  for (const [sent, requestId] of before) {
    if (sent === url || sent === bare) kept.set(sent, requestId);
  }
  dropRequests(new Map([...before].filter(([sent]) => !kept.has(sent))));
  const job = { token: Symbol(id), requests: kept, chosen: null };
  attaching.set(id, job);
  const current = () => attaching.get(id)?.token === job.token;
  clearPreview(li);
  say(li, "fetching");
  const tries = [fetched(id, url, job), bare ? fetched(id, bare, job) : null];
  const [pasted, plain] = await Promise.allSettled(tries.filter(Boolean));
  if (!current()) return;
  let chosen = pasted.status === "fulfilled" ? pasted.value : null;
  let stripped = false;
  if (plain?.status === "fulfilled" && (!chosen || larger(chosen, plain.value) === "b")) {
    chosen = plain.value;
    stripped = true;
  }
  if (!chosen) {
    const reason = pasted.reason;
    if (reason instanceof Refusal && reason.key === null) return;
    if (reason instanceof Refusal) say(li, reason.key, reason.params);
    else say(li, "unreadable");
    return;
  }
  job.chosen = chosen;
  say(li, null);
  showPreview(li, chosen, stripped);
}

const hex = (buffer) =>
  [...new Uint8Array(buffer)].map((b) => b.toString(16).padStart(2, "0")).join("");

const RACE_CODES = new Set(["40001", "23505"]);

// Saving (D7): the bytes as they came, at <体現形_id>/<sha256>.<ext>; an
// object already at that path is the same content. Then the main 書影, the
// request rows go, and the row leaves the list.
async function saveCover(li) {
  const id = Number(li.dataset.manifestationId);
  const job = attaching.get(id);
  if (!job?.chosen) return;
  const { bytes, mime } = job.chosen;
  for (const button of li.querySelectorAll(".preview button")) button.disabled = true;
  say(li, "saving");
  try {
    const path = objectPath(id, hex(await crypto.subtle.digest("SHA-256", bytes)), mime);
    const { error: uploadError } = await db.storage
      .from("cover_image")
      .upload(path, new Blob([bytes], { type: mime }), { contentType: mime, upsert: false });
    // Storage's duplicate, seen live on the stack (2026-12-22): a
    // StorageApiError with status 400, statusCode "409" and the message "The
    // resource already exists".
    const exists = uploadError && String(uploadError.statusCode) === "409";
    if (uploadError && !exists) throw uploadError;
    // Two tabs saving a main cover for one volume at once can give a
    // serialization failure (40001) or a unique violation (23505, the one-main
    // index); the function unmarks the other main, so a second try succeeds
    // (#467). Once is enough: a failure after it is shown plainly.
    const attach = () =>
      db.rpc("attach_main_cover", { 体現形_id: id, image_path: path, image_mime: mime });
    let { error } = await attach();
    if (error && RACE_CODES.has(error.code)) ({ error } = await attach());
    if (error) throw error;
  } catch (error) {
    console.error("cover save failed", error);
    if (RACE_CODES.has(error?.code)) {
      say(li, "saveRace");
    } else {
      const detail = error?.message || error?.code;
      say(li, detail ? "saveFailedWith" : "saveFailed", detail ? { detail } : null);
    }
    for (const button of li.querySelectorAll(".preview button")) button.disabled = false;
    return;
  }
  attaching.delete(id);
  await dropRequests(job.requests);
  clearPreview(li);
  rows = rows.filter((row) => row["体現形_id"] !== id);
  const section = li.closest("section");
  li.remove();
  if (section && !section.querySelector("li.row")) section.remove();
  renderChips();
  applyChips();
}

function cancelCover(li) {
  const id = Number(li.dataset.manifestationId);
  const job = attaching.get(id);
  attaching.delete(id);
  if (job) dropRequests(job.requests);
  clearPreview(li);
  say(li, null);
}

// A paste on a row's URL field (D3): a URL is fetched; a clipboard image
// with no URL, or other text, is refused.
$("#list").addEventListener("paste", (event) => {
  const field = event.target.closest?.("input.cover-url");
  if (!field) return;
  const li = field.closest("li.row");
  const data = event.clipboardData;
  const text = data?.getData("text/uri-list") || data?.getData("text/plain") || "";
  event.preventDefault();
  if (!text.trim()) {
    const files = data?.files?.length || data?.types?.includes("Files");
    say(li, files ? "copyAddress" : "nothingPasted");
    return;
  }
  const url = urlFromPaste(text);
  if (!url) {
    say(li, "notUrl");
    return;
  }
  field.value = url;
  attachUrl(li, url);
});

// Enter in the field: its URL, as if pasted.
$("#list").addEventListener("keydown", (event) => {
  const field = event.target.closest?.("input.cover-url");
  if (!field || event.key !== "Enter" || event.isComposing) return;
  const li = field.closest("li.row");
  const url = urlFromPaste(field.value);
  if (url) attachUrl(li, url);
  else say(li, "notUrl");
});

// A drop on a row (D3): an image dragged from another tab is taken by its
// URL; files alone (from Finder) are refused.
$("#list").addEventListener("dragover", (event) => {
  if (event.target.closest?.("li.row")) event.preventDefault();
});
$("#list").addEventListener("drop", (event) => {
  const li = event.target.closest?.("li.row");
  if (!li) return;
  event.preventDefault();
  const data = event.dataTransfer;
  const url = urlFromDrop({
    uriList: data?.getData("text/uri-list"),
    html: data?.getData("text/html"),
  });
  if (url) {
    li.querySelector("input.cover-url").value = url;
    attachUrl(li, url);
  } else if (data?.files?.length || data?.types?.includes("Files")) {
    say(li, "copyAddress");
  } else {
    say(li, "notUrl");
  }
});

$("#list").addEventListener("click", (event) => {
  const li = event.target.closest?.("li.row");
  if (!li) return;
  if (event.target.closest(".preview button.save")) saveCover(li);
  else if (event.target.closest(".preview button.cancel")) cancelCover(li);
});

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

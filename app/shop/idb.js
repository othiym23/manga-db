// A small promise wrapper over IndexedDB (design D8, D9; no `idb` dependency).
// Database `shop`, version 2 (version 1 had every store but `photos`):
//   snapshot   name → {rows, fetched_at}            (out-of-line keys)
//   outbox     {op_id, kind, payload, created_at, attempts, last_error},
//              index created_at (replay order)
//   attention  writes refused for a reason a retry can't fix (keyPath op_id)
//   adds       local adds and their mirrored outcomes (keyPath op_id)
//   images     Storage path → {type, bytes}         (out-of-line keys)
//   prefs      name → value: preset, filter, lang, newStores, lastSync,
//              amazonNone, amazonFailed (cache.js: ISBN-10 → checked at)
//              (out-of-line keys)
//   photos     key → {type, bytes}: a 同人誌's cover photo, reduced, waiting
//              for its entry to upload (photo.js; doujinshi-entry D19)
//              (out-of-line keys)
//   cart       the 会計 board (out-of-line keys; cart.js's header):
//              個別資料 id → the copy's status before the cart;
//              "copy:<id>" → {key, copy, added_at}, when it went in;
//              "isbn:…" → an ISBN-only line {key, isbn, added_at};
//              "jan:<code>:<uuid>" → a magazine issue's line by its 491
//              code {key, jan, label, added_at} (shop-magazines D11);
//              "other:…" → an uncatalogued line {key, other, added_at}

const NAME = "shop";
const VERSION = 2;

let opening = null;

// Version 1's stores.
function createVersion1(db) {
  db.createObjectStore("snapshot");
  db.createObjectStore("outbox", { keyPath: "op_id" }).createIndex(
    "created_at",
    "created_at",
  );
  db.createObjectStore("attention", { keyPath: "op_id" });
  db.createObjectStore("adds", { keyPath: "op_id" });
  db.createObjectStore("images");
  db.createObjectStore("prefs");
  db.createObjectStore("cart");
}

export function openShopDb() {
  opening ??= new Promise((resolve, reject) => {
    const request = indexedDB.open(NAME, VERSION);
    // Each step runs only for a database older than it, so an upgrade keeps
    // every store it already has (doujinshi-entry D19).
    request.onupgradeneeded = (event) => {
      const db = request.result;
      if (event.oldVersion < 1) createVersion1(db);
      if (event.oldVersion < 2) db.createObjectStore("photos");
    };
    request.onsuccess = () => {
      const db = request.result;
      // Another tab's upgrade: close, so it isn't blocked; reopen on next use.
      db.onversionchange = () => {
        db.close();
        opening = null;
      };
      resolve(db);
    };
    request.onerror = () => {
      opening = null;
      reject(request.error);
    };
  });
  return opening;
}

// Runs fn(transaction) in one transaction over `stores` and resolves with fn's
// result once the transaction has committed (rejects if it aborts). fn must
// issue its requests synchronously or chained on request callbacks: awaiting
// anything else lets the transaction auto-commit.
export async function tx(stores, mode, fn) {
  const db = await openShopDb();
  return new Promise((resolve, reject) => {
    const transaction = db.transaction(stores, mode);
    let result;
    transaction.oncomplete = () => resolve(result);
    // A failed request's error reaches here before the transaction aborts,
    // while transaction.error is still null: report the request's.
    transaction.onerror = (event) => reject(event.target.error ?? transaction.error);
    transaction.onabort = () => reject(transaction.error ?? new Error("aborted"));
    try {
      result = fn(transaction);
    } catch (error) {
      transaction.abort();
      reject(error);
    }
  });
}

export async function get(store, key) {
  let request;
  await tx([store], "readonly", (t) => {
    request = t.objectStore(store).get(key);
  });
  return request.result;
}

export function put(store, value, key) {
  return tx([store], "readwrite", (t) => {
    const os = t.objectStore(store);
    if (key === undefined) os.put(value);
    else os.put(value, key);
  });
}

export function del(store, key) {
  return tx([store], "readwrite", (t) => {
    t.objectStore(store).delete(key);
  });
}

// Every key in the store, in key order.
export async function keys(store) {
  let request;
  await tx([store], "readonly", (t) => {
    request = t.objectStore(store).getAllKeys();
  });
  return request.result;
}

// Every value in the store, in key order, or in `index` order when given.
export async function all(store, index) {
  let request;
  await tx([store], "readonly", (t) => {
    const os = t.objectStore(store);
    request = (index ? os.index(index) : os).getAll();
  });
  return request.result;
}

// The cart (spec client/shopping-pwa: Putting a copy in the cart; design D5).
// 「カゴに入れる」 queues a compare-and-set from the status the card showed to
// `in cart`, and saves that status in the `cart` store (個別資料 id → status);
// 「カゴの中 ✓」 queues the way back. Both go through the outbox, so they work
// offline. A row is any snapshot row with 個別資料_id and status: a book copy
// from shop_copy now, a 同人誌 copy later (plan Task 14).
import { get } from "./idb.js";
import { enqueue, setLocalStatus } from "./sync.js";

export const IN_CART = "in cart";

// Review Focus 2: a copy put in the cart elsewhere (Studio, another device,
// before a reinstall) has no saved status here, and returns to `want`.
const UNKNOWN_EARLIER = "want";

// How the attention list names the copy.
function labelOf(row) {
  return [row["著作の優先タイトル"] ?? row.title, row["巻次"]]
    .filter((part) => part != null && part !== "")
    .join(" ");
}

// Copies with a toggle being queued: a second tap waits for the first.
const busy = new Set();

// Toggles a copy from the status it showed into the cart, or back out.
// Resolves with the status queued, or null when a toggle was already running.
export async function toggleCart(row) {
  const id = row["個別資料_id"];
  if (busy.has(id)) return null;
  busy.add(id);
  try {
    const from = row.status;
    const into = from !== IN_CART;
    const to = into ? IN_CART : ((await get("cart", id)) ?? UNKNOWN_EARLIER);
    await enqueue("status", { id, from, to, label: labelOf(row) }, (t) => {
      setLocalStatus(t, id, to);
      const cart = t.objectStore("cart");
      if (into) cart.put(from, id);
      else cart.delete(id);
    });
    return to;
  } finally {
    busy.delete(id);
  }
}

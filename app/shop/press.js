// A press guard for a list whose redraws replace its buttons (cart-tap-race
// D1–D3, shared with 新刊 by triage-robustness D1). A press that ends on a
// button other than the one it began on is no click (WebKit sends none), so a
// tap spanning a redraw was lost (#295, #453). While a press on the list is in
// progress, a redraw is owed instead, with the list aria-busy, and runs once
// the press ends: with a mouse, a release's click is dispatched in the same
// task as its pointerup, so the owed redraw waits for the next task; on iOS
// the click comes later, from the tap gesture, hit-tested at the touch point.
// A press older than PRESS_LIMIT_MS holds nothing, so a lost pointerup can't
// freeze the list (D3).
const PRESS_LIMIT_MS = 5000;

// `list`'s guard: pressing() while a press on it is in progress, and
// owe(redraw), which keeps the latest redraw owed and returns a promise of
// its result once it has run.
export function pressGuard(list) {
  let pressedAt = null;
  let owed = null;

  const pressing = () => pressedAt !== null && Date.now() - pressedAt < PRESS_LIMIT_MS;

  function pay() {
    const debt = owed;
    if (!debt) return;
    owed = null;
    clearTimeout(debt.timer);
    list.removeAttribute("aria-busy");
    Promise.resolve()
      .then(debt.redraw)
      .then(debt.resolve, debt.reject);
  }

  function owe(redraw) {
    if (!owed) {
      owed = {};
      owed.promise = new Promise((resolve, reject) => {
        owed.resolve = resolve;
        owed.reject = reject;
      });
      owed.timer = setTimeout(pay, PRESS_LIMIT_MS - (Date.now() - pressedAt));
      list.setAttribute("aria-busy", "true");
    }
    owed.redraw = redraw;
    return owed.promise;
  }

  list.addEventListener("pointerdown", () => {
    pressedAt = Date.now();
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    document.addEventListener(
      type,
      () => {
        if (pressedAt === null) return;
        pressedAt = null;
        setTimeout(pay, 0);
      },
      true,
    );
  }

  return { pressing, owe };
}

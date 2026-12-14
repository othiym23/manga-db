// The JA/EN label table (spec client/shopping-pwa: Japanese first; design D8).
// Japanese is the default; the data labels are glossary terms.

export const LABELS = {
  ja: {
    appName: "漫画女神",
    lang: "EN",
    signin: "サインイン",
    signout: "サインアウト",
    email: "メールアドレス",
    password: "パスワード",
    code: "確認コード",
    verify: "確認",
    codeFormat: "6桁の数字を入力してください",
    noFactor:
      "確認コードの設定がありません。scripts/deploy/owner_mfa.py で登録してください。",
    loading: "読み込み中…",
    offline: "オフライン",
    scan: "スキャン",
    search: "検索",
    checkout: "会計",
    presetWant: "欲しい物",
    presetUsed: "古本屋",
    presetMarket: "即売会",
    empty: "該当する資料はありません",
    publisher: "出版社",
    series: "レーベル",
    noPublisher: "出版社なし",
    noSeries: "レーベルなし",
    store: "小売店",
    anyStore: "店を選ばない",
    section: "売場",
    anySection: "売場を選ばない",
    refine: "絞り込み",
    audience: "対象利用者",
    form: "著作の形式",
    clearFilter: "絞り込みを解除",
    cover: "書影",
    mark: "マーク",
    addToCart: "カゴに入れる",
    inCart: "カゴの中 ✓",
    pending: "送信待ち",
    send: "同期",
    attention: "要確認",
    changedElsewhere: "他で変更済み",
    nowStatus: "現在",
    purchase: "購入",
    dismiss: "消去",
    confirmDismissPurchase:
      "この購入は記録されていません。消去するとレシートの内容はこの端末からも消えます。消去しますか？",
    confirmSignOut:
      "未送信の変更が {n} 件あります。端末に残り、次のサインイン後に送信されます。サインアウトしますか？",
    purchasedAt: "日時",
    chooseStore: "小売店を選んでください",
    boardEmpty: "カゴは空です",
    price: "価格",
    linesSum: "明細の合計",
    unpriced: "未入力",
    receiptTotal: "レシートの合計",
    taxIncluded: "うち消費税",
    removeFromCart: "カゴから外す",
    recordPurchase: "購入を記録",
    scanToAdd: "＋ スキャンして追加",
    scanIntoBoard: "会計に追加します",
    cameraUnavailable: "カメラを使えません。ISBNを入力してください",
    scanUpper: "上段のバーコードをスキャンしてください",
    invalidIsbn: "ISBNが正しくありません",
    isbn: "ISBN",
    lookUp: "照会",
    owned: "所蔵済み",
    listed: "リストにあり",
    waiting: "追加待ち",
    untracked: "未登録",
    add: "追加",
    sameIsbnOnBoard: "同じISBNがもう明細にあります（{n}冊目）",
    sameIsbnInCart: "このISBNの資料はもうカゴにあります（{n}冊目）",
    addFailed: "追加できませんでした",
    knownOnly: "記録あり（リスト外）",
    "status.pending": "保留",
    "status.research": "調査中",
    "status.queued": "購入予定",
    "status.want": "欲しい",
    "status.in cart": "カゴの中",
    "status.proxy request": "代行依頼",
    "status.ordered": "注文済み",
    "status.out of print": "品切れ・絶版",
    "status.digital-only": "電子のみ",
    "status.purchased": "購入済み",
    "status.shelved": "本棚",
    "status.boxed": "箱詰め",
    "status.stored": "保管",
    "status.superseded": "旧版",
    "status.duplicate": "重複",
    "status.damaged": "破損",
  },
  en: {
    appName: "漫画女神",
    lang: "日本語",
    signin: "Sign in",
    signout: "Sign out",
    email: "Email",
    password: "Password",
    code: "Verification code",
    verify: "Verify",
    codeFormat: "Enter the 6-digit code",
    noFactor:
      "This account has no verification-code factor. Enrol one with scripts/deploy/owner_mfa.py.",
    loading: "Loading…",
    offline: "Offline",
    scan: "Scan",
    search: "Search",
    checkout: "Checkout",
    presetWant: "Want list",
    presetUsed: "Used bookstore",
    presetMarket: "Market",
    empty: "Nothing to show",
    publisher: "Publisher",
    series: "Imprint",
    noPublisher: "No publisher",
    noSeries: "No imprint",
    store: "Store",
    anyStore: "Any store",
    section: "Section",
    anySection: "Any section",
    refine: "Filter",
    audience: "Audience",
    form: "Genre and form",
    clearFilter: "Clear filter",
    cover: "Cover",
    mark: "Imprint mark",
    addToCart: "Add to cart",
    inCart: "In cart ✓",
    pending: "Waiting to send",
    send: "Sync",
    attention: "Needs attention",
    changedElsewhere: "Changed elsewhere",
    nowStatus: "now",
    purchase: "Purchase",
    dismiss: "Dismiss",
    confirmDismissPurchase:
      "This purchase was not recorded. Dismissing it deletes the receipt from this device too. Dismiss it?",
    confirmSignOut:
      "{n} changes are not sent yet. They stay on this device and are sent after the next sign-in. Sign out?",
    purchasedAt: "Date and time",
    chooseStore: "Choose a store",
    boardEmpty: "The cart is empty",
    price: "Price",
    linesSum: "Sum of lines",
    unpriced: "not entered",
    receiptTotal: "Receipt total",
    taxIncluded: "Of which tax",
    removeFromCart: "Remove from cart",
    recordPurchase: "Record purchase",
    scanToAdd: "+ Scan to add",
    scanIntoBoard: "Adds to the checkout",
    cameraUnavailable: "The camera is not available. Type the ISBN",
    scanUpper: "Scan the upper barcode",
    invalidIsbn: "Not a valid ISBN",
    isbn: "ISBN",
    lookUp: "Look up",
    owned: "Owned",
    listed: "On a list",
    waiting: "Waiting to be added",
    untracked: "Not tracked",
    add: "Add",
    sameIsbnOnBoard: "This ISBN is already on the receipt (copy {n})",
    sameIsbnInCart: "A copy of this ISBN is already in the cart (copy {n})",
    addFailed: "Could not add it",
    knownOnly: "In the database, not on a list",
    "status.pending": "Pending",
    "status.research": "Research",
    "status.queued": "Queued",
    "status.want": "Want",
    "status.in cart": "In cart",
    "status.proxy request": "Proxy request",
    "status.ordered": "Ordered",
    "status.out of print": "Out of print",
    "status.digital-only": "Digital only",
    "status.purchased": "Purchased",
    "status.shelved": "Shelved",
    "status.boxed": "Boxed",
    "status.stored": "Stored",
    "status.superseded": "Superseded",
    "status.duplicate": "Duplicate",
    "status.damaged": "Damaged",
  },
};

let lang = "ja";

export const currentLang = () => lang;

export function setLang(value) {
  lang = value === "en" ? "en" : "ja";
}

// A label in the current language; a missing key shows itself, so a gap in
// the table is visible rather than blank.
export function t(key) {
  return LABELS[lang][key] ?? key;
}

// Fills [data-i18n] (text), [data-i18n-label] (aria-label) and
// [data-error-key] (an error line holding a label) under root; for the whole
// document also the page language, title and the language button.
export function applyLabels(root = document) {
  if (root === document) {
    document.documentElement.lang = lang;
    document.title = t("appName");
    const button = document.getElementById("lang");
    if (button) button.textContent = t("lang");
  }
  for (const el of root.querySelectorAll("[data-i18n]")) {
    el.textContent = t(el.dataset.i18n);
  }
  for (const el of root.querySelectorAll("[data-error-key]")) {
    el.textContent = t(el.dataset.errorKey);
  }
  for (const el of root.querySelectorAll("[data-i18n-label]")) {
    el.setAttribute("aria-label", t(el.dataset.i18nLabel));
  }
}

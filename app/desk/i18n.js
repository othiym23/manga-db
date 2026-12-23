// The desk's strings in both languages (cover-attach D1; spec client/app-design:
// Every string has both languages). Japanese is the default; the choice is
// kept on the device.

export const LABELS = {
  ja: {
    "title.covers": "表紙",
    loading: "読み込み中…",
    loadFailed: "読み込めませんでした",
    signin: "サインイン",
    signout: "サインアウト",
    email: "メールアドレス",
    password: "パスワード",
    code: "確認コード",
    verify: "確認",
    noFactor: "このアカウントには二段階認証が設定されていません",
    codeFormat: "6桁の数字を入力してください",
    otherLang: "English",
    "group.owned": "所有",
    "group.wanted": "欲しい",
    "group.queued": "後で",
    "group.digital": "電子のみ",
    chips: "絞り込み",
    empty: "表紙のない資料はありません",
    noGroups: "表示する区分がありません",
    noneInGroups: "選んだ区分に表紙のない資料はありません",
    amazon: "Amazon",
    publisher: "出版社のページ",
    noCover: "表紙なし",
    amazonStandIn: "Amazonの仮表紙",
    coverUrl: "画像のURLを貼り付け",
  },
  en: {
    "title.covers": "Covers",
    loading: "Loading…",
    loadFailed: "Failed to load",
    signin: "Sign in",
    signout: "Sign out",
    email: "Email",
    password: "Password",
    code: "Verification code",
    verify: "Verify",
    noFactor: "This account has no second factor set up",
    codeFormat: "Enter the 6-digit code",
    otherLang: "日本語",
    "group.owned": "Owned",
    "group.wanted": "Wanted",
    "group.queued": "Later",
    "group.digital": "Digital only",
    chips: "Filter",
    empty: "Every volume has a cover",
    noGroups: "No group is chosen",
    noneInGroups: "Every volume in the chosen groups has a cover",
    amazon: "Amazon",
    publisher: "Publisher's page",
    noCover: "No cover",
    amazonStandIn: "Amazon's stand-in",
    coverUrl: "Paste an image URL",
  },
};

const LANG_KEY = "desk.lang";

let lang = (() => {
  try {
    return localStorage.getItem(LANG_KEY) === "en" ? "en" : "ja";
  } catch {
    return "ja";
  }
})();

export const currentLang = () => lang;

export function setLang(value) {
  lang = value === "en" ? "en" : "ja";
  try {
    localStorage.setItem(LANG_KEY, lang);
  } catch {
    // Storage refused: the choice lasts for this page only.
  }
}

// A label in the current language; a missing key shows itself.
export function t(key) {
  return LABELS[lang][key] ?? key;
}

// Fills [data-i18n] (text), [data-i18n-label] (aria-label) and
// [data-i18n-placeholder] under root; for the whole document also the page
// language and title (`titleKey`).
export function applyLabels(root = document, titleKey = null) {
  if (root === document) {
    document.documentElement.lang = lang;
    if (titleKey) document.title = t(titleKey);
  }
  for (const el of root.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  for (const el of root.querySelectorAll("[data-i18n-label]")) {
    el.setAttribute("aria-label", t(el.dataset.i18nLabel));
  }
  for (const el of root.querySelectorAll("[data-i18n-placeholder]")) {
    el.placeholder = t(el.dataset.i18nPlaceholder);
  }
}

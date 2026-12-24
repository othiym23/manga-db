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
    fetching: "取得中…",
    viaBrowser: "ブラウザで取得",
    viaServer: "サーバーで取得",
    smallImage: "小さい画像です（1000px未満）",
    stripped: "サイズ指定を外した画像（{size}）",
    save: "保存",
    cancel: "やめる",
    saving: "保存中…",
    saveFailed: "保存できませんでした",
    saveFailedWith: "保存できませんでした（{detail}）",
    saveRace: "保存できませんでした。もう一度保存してください",
    nothingPasted: "貼り付けたものがありません",
    copyAddress: "画像のアドレスをコピーしてください",
    notUrl: "画像のアドレスではありません",
    noAnswer: "取得サービスが応答しません。同じアドレスをもう一度貼り付けると結果を確認します",
    unreadable: "画像を読み込めません",
    "refusal.bad_scheme": "http・https のアドレスではありません",
    "refusal.private_address": "内部のアドレスには取りに行きません",
    "refusal.not_found": "サイトが拒否しました（{status}）",
    "refusal.not_found_bare": "サイトが拒否しました",
    "refusal.not_image": "画像ではありません",
    "refusal.too_large": "大きすぎます（10MB超）",
    "refusal.timeout": "時間切れです",
    "refusal.network": "サイトにつながりません",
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
    fetching: "Fetching…",
    viaBrowser: "Fetched by the browser",
    viaServer: "Fetched by the server",
    smallImage: "Small image (under 1000px)",
    stripped: "Image without the size code ({size})",
    save: "Save",
    cancel: "Cancel",
    saving: "Saving…",
    saveFailed: "Could not save",
    saveFailedWith: "Could not save ({detail})",
    saveRace: "Could not save. Save it again",
    nothingPasted: "Nothing was pasted",
    copyAddress: "Copy the image's address instead",
    notUrl: "Not an image address",
    noAnswer: "The fetcher hasn't answered. Paste the same address again to check for the result",
    unreadable: "The image can't be read",
    "refusal.bad_scheme": "Not an http or https address",
    "refusal.private_address": "Won't fetch from an internal address",
    "refusal.not_found": "The site refused ({status})",
    "refusal.not_found_bare": "The site refused",
    "refusal.not_image": "Not an image",
    "refusal.too_large": "Too large (over 10MB)",
    "refusal.timeout": "Timed out",
    "refusal.network": "Can't reach the site",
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

// A label in the current language, its `{name}`s filled from params; a
// missing key shows itself.
export function t(key, params = null) {
  const label = LABELS[lang][key] ?? key;
  return params ? label.replace(/\{(\w+)\}/g, (all, name) => params[name] ?? all) : label;
}

// Fills [data-i18n] (text, with the JSON params in data-i18n-params),
// [data-i18n-label] (aria-label) and [data-i18n-placeholder] under root; for
// the whole document also the page language and title (`titleKey`).
export function applyLabels(root = document, titleKey = null) {
  if (root === document) {
    document.documentElement.lang = lang;
    if (titleKey) document.title = t(titleKey);
  }
  for (const el of root.querySelectorAll("[data-i18n]")) {
    const params = el.dataset.i18nParams ? JSON.parse(el.dataset.i18nParams) : null;
    el.textContent = t(el.dataset.i18n, params);
  }
  for (const el of root.querySelectorAll("[data-i18n-label]")) {
    el.setAttribute("aria-label", t(el.dataset.i18nLabel));
  }
  for (const el of root.querySelectorAll("[data-i18n-placeholder]")) {
    el.placeholder = t(el.dataset.i18nPlaceholder);
  }
}

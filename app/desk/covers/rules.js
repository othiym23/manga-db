// The 表紙 page's pure rules (cover-attach D2): the groups a row is listed
// under, its two links, and the list's order. No DOM, so bun can import it.

// The view's groups, in its order (cover_gaps.groups), and the chips' order.
export const GROUPS = ["owned", "wanted", "queued", "digital"];

// The groups a cover_gaps row is listed under, in GROUPS order.
export function groupOf(row) {
  const groups = row.groups ?? [];
  return GROUPS.filter((group) => groups.includes(group));
}

// The stored amazon_url, else Amazon's search for the ISBN.
export function amazonLink(row) {
  if (row.amazon_url) return row.amazon_url;
  return `https://www.amazon.co.jp/s?k=${encodeURIComponent(row.isbn ?? "")}`;
}

// The stored publisher_url, else the 出版社's homepage_url, else none.
export function publisherLink(row) {
  return row.publisher_url || row.homepage_url || null;
}

const collator = new Intl.Collator("ja", { numeric: true });

// Compares two keys with the collator; a missing key sorts last.
function byText(a, b) {
  if (a == null || b == null) return (a == null) - (b == null);
  return collator.compare(String(a), String(b));
}

// 出版社 › シリーズ (none last), then the title, then natural 巻次 (25.2
// before 25.10), as the shop's want list; the 体現形 id breaks a tie.
export function ordered(rows) {
  const keys = ["出版社", "シリーズ", "著作の優先タイトル", "巻次"];
  return [...rows].sort((a, b) => {
    for (const key of keys) {
      const order = byText(a[key], b[key]);
      if (order) return order;
    }
    return a["体現形_id"] - b["体現形_id"];
  });
}

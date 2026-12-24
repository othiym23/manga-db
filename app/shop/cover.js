// Amazon's cover image by ISBN (shop-adds-polish D13, moved out of adds.js by
// pwa-amazon-covers D1). The address, the test for the host's "no image"
// reply, and the <img> built from them. Only `amazonImg` touches the DOM, so
// bun can import the rest.
import { isbn10 } from "./isbn.js";

export const COVER_HOST = "https://images-na.ssl-images-amazon.com";

// The ISBN-10 of a 978 ISBN (hyphens allowed), or null: a 979 ISBN and a
// missing ISBN have none, so no request is made.
export function amazonCode(isbn) {
  return isbn10(String(isbn ?? "").replaceAll("-", ""));
}

// The address of an ISBN-10's image.
export const coverUrlOf = (code) => `${COVER_HOST}/images/P/${code}.09.LZZZZZZZ.jpg`;

export function amazonCoverUrl(isbn) {
  const code = amazonCode(isbn);
  return code ? coverUrlOf(code) : null;
}

// The host answers a book it has no image for with a 1 × 1 GIF (checked live,
// 2026-12-20). Decoded size decides, never byte count or MIME type.
export function isPlaceholder(width, height) {
  return width <= 1 && height <= 1;
}

// The small Amazon mark under Amazon's image (the owner's file, staged like
// the app icons; a grey placeholder in the repository).
export function amazonMark(src, label) {
  const img = document.createElement("img");
  img.className = "amazon-mark";
  img.src = src;
  img.alt = label;
  img.title = label;
  img.setAttribute("decoding", "async");
  return img;
}

// The <img> for an ISBN: lazy, async, no Referer, hidden on a failed load or
// the placeholder; null when the ISBN has no address. It does not check
// navigator.onLine: the add card does, and the triage page is online only.
export function amazonImg(isbn) {
  const url = amazonCoverUrl(isbn);
  if (!url) return null;
  const img = document.createElement("img");
  img.alt = "";
  img.setAttribute("loading", "lazy");
  img.setAttribute("decoding", "async");
  img.setAttribute("referrerpolicy", "no-referrer");
  // A CORS request without credentials (the host sends access-control-allow-origin: *).
  img.crossOrigin = "anonymous";
  img.addEventListener("load", () => {
    if (isPlaceholder(img.naturalWidth, img.naturalHeight)) img.hidden = true;
  });
  img.addEventListener("error", () => {
    img.hidden = true;
  });
  img.src = url;
  return img;
}

// The add's cover (shop-adds-polish D13; spec: An add's cover, when shown, is
// never stored): a fixed 52 × 74 box, always drawn so the card's layout never
// depends on the image, holding Amazon's image (`amazonImg`: by the
// ISBN-10, a 978 ISBN only, the host's 1 × 1 "no image" reply hidden), set
// only while online. The service worker ignores cross-origin requests and the
// precache never names the host, so the app stores no cover here; the
// browser's own HTTP cache is not the app's. The 会計 board's ISBN-only lines
// use it too (receipt-details D27), and 検索's add matches
// (shop-doujinshi-covers D7).
export function coverNode(isbn) {
  const box = document.createElement("div");
  box.className = "cover";
  if (!navigator.onLine) return box;
  const img = amazonImg(isbn);
  if (img) box.append(img);
  return box;
}

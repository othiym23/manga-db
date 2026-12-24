// A 同人誌's cover photo on the device (change doujinshi-entry D18, D19): its
// reduction, its digest and the room check. Taking it and showing it are
// entry-form.js's; keeping it until it uploads is idb.js's `photos` store.
import { hasRoom } from "./cache.js";

export const LONG_EDGE = 1600;
export const QUALITY = 0.85;

// The photo decoded upright (imageOrientation "from-image" applies the EXIF
// orientation, so a phone held sideways gives an upright cover; no resize
// options, which Safari 16.7 lacks), drawn on white (a transparent PNG or
// WebP would otherwise turn black as a JPEG) to a canvas whose long edge is
// at most LONG_EDGE (never enlarged), and encoded as JPEG at QUALITY.
// Re-encoding drops the EXIF, GPS included.
// toBlob("image/jpeg") answers with the blob's own type when the browser can't
// write JPEG (WebKit may give PNG): that type is kept, so the stored bytes
// and the object path's extension agree. Rejects when the image can't be
// decoded or encoded.
// A browser whose ImageOrientation enum predates "from-image" refuses it
// with a TypeError (WebIDL); the photo is then decoded with the defaults.
async function decodeUpright(file) {
  try {
    return await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch (error) {
    if (!(error instanceof TypeError)) throw error;
    return createImageBitmap(file);
  }
}

export async function reducePhoto(file) {
  const bitmap = await decodeUpright(file);
  let canvas = null;
  try {
    const scale = Math.min(1, LONG_EDGE / Math.max(bitmap.width, bitmap.height));
    const width = Math.max(1, Math.round(bitmap.width * scale));
    const height = Math.max(1, Math.round(bitmap.height * scale));
    canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    context.fillStyle = "#fff";
    context.fillRect(0, 0, width, height);
    context.drawImage(bitmap, 0, 0, width, height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", QUALITY));
    if (!blob) throw new Error("the photo could not be encoded");
    return { type: blob.type, bytes: await blob.arrayBuffer(), width, height };
  } finally {
    bitmap.close?.();
    // WebKit frees a canvas's backing store only at garbage collection.
    if (canvas) canvas.width = canvas.height = 0;
  }
}

// The lower-case hex SHA-256 of the bytes: the object path's name (D18).
export async function sha256Hex(bytes) {
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// Whether the photo leaves room to spare (D19): at most half the free space,
// as `hasRoom` for the images. With no estimate, there is nothing to check.
export async function roomFor(bytes) {
  const estimate = await navigator.storage?.estimate?.().catch(() => null);
  return hasRoom(estimate, 1, bytes.byteLength);
}

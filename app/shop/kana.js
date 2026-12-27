// Kana, shared by the 同人誌 entry's readings (entry.js) and the creator line
// (creators.js). Pure, with no imports.

// The iPhone's kana keyboard types hiragana. NFKC first (half-width
// katakana, U+3000, and compatibility forms such as ゟ, which become
// hiragana), then each hiragana becomes its katakana (U+3041–U+3096, +0x60).
// Untrimmed, for the reading field as it is typed: a trim there would eat
// the space after a 「, 」 still being typed (entry-form.js).
export function kanaReading(text) {
  return String(text ?? "").normalize("NFKC").replace(/[\u3041-\u3096]/g, (c) =>
    String.fromCharCode(c.charCodeAt(0) + 0x60),
  );
}

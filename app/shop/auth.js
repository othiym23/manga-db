// Sign-in to aal2 (design D12), ported from app/triage/triage.js: password,
// then a TOTP code. supabase-js is the vendored UMD bundle (window.supabase),
// and config.js, which is not in git, exports the anon key (as triage, D2).
import { anonKey } from "./config.js";

// D8: its own storageKey, so the session can't collide with triage's even if
// /shop/ and /triage/ turn out to share storage.
export const db = window.supabase.createClient(window.location.origin, anonKey, {
  auth: { storageKey: "manga-megami-shop" },
});

// The view the session's assurance level calls for, read afresh each time.
// getAuthenticatorAssuranceLevel() decodes the stored JWT locally, so this
// answers offline too (D12).
export async function assuranceView() {
  const { data, error } = await db.auth.mfa.getAuthenticatorAssuranceLevel();
  if (error || !data.currentLevel) return "signin";
  if (data.currentLevel === "aal2") return "app";
  if (data.nextLevel === "aal2") return "otp";
  return "nofactor";
}

// After a 401 or 403, re-read the assurance level. Returns true when the
// session is no longer at aal2; app.js then leaves the app view on the
// `shop:auth` event this sends (its detail is the new view).
export async function leftAfterAuthError(status) {
  if (status !== 401 && status !== 403) return false;
  const view = await assuranceView();
  if (view === "app") return false;
  document.dispatchEvent(new CustomEvent("shop:auth", { detail: view }));
  return true;
}

// Each returns {error}: null, a server error (with .message), or {key} for a
// label (app.js shows it in the form's error line).
export async function signIn(email, password) {
  const { error } = await db.auth.signInWithPassword({ email, password });
  return { error };
}

export async function verifyCode(input) {
  const { data: factors, error: listError } = await db.auth.mfa.listFactors();
  if (listError) return { error: listError };
  const factor = factors.totp[0]; // listFactors' totp holds verified factors
  if (!factor) return { error: { key: "noFactor" } };
  // Full-width digits and stray spaces, as a Japanese IME types them.
  const code = String(input).normalize("NFKC").replace(/\s+/g, "");
  if (!/^[0-9]{6}$/.test(code)) return { error: { key: "codeFormat" } };
  const { error } = await db.auth.mfa.challengeAndVerify({
    factorId: factor.id,
    code,
  });
  return { error };
}

export function signOut() {
  return db.auth.signOut();
}

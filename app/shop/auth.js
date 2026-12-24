// Sign-in to aal2 (design D12), ported from app/triage/triage.js: password,
// then a TOTP code. supabase-js is the vendored UMD bundle (window.supabase),
// and config.js, which is not in git, exports the anon key (as triage, D2).
import { anonKey } from "./config.js";

// D8: its own storageKey, so the session can't collide with triage's even if
// /shop/ and /triage/ turn out to share storage.
const STORAGE_KEY = "manga-megami-shop";

export const db = window.supabase.createClient(window.location.origin, anonKey, {
  auth: { storageKey: STORAGE_KEY },
});

// Each API request the sync makes (a replay, a snapshot page): shop Wi-Fi
// can hang a request, and a hung one would hold the sync's single flight and
// Web Lock until WebKit's own fetch timeout. A timeout answers as no answer,
// so the pass stops and the app shows offline.
export const REQUEST_TIMEOUT_MS = 15000;

// Runs build(signal), a postgrest-js request, for at most `ms`: past that it
// is aborted and answers as no answer (status 0). The race also bounds
// supabase-js's own token refresh, which the abort can't reach.
export async function timed(build, ms) {
  const controller = new AbortController();
  let timer;
  const timeout = new Promise((resolve) => {
    timer = setTimeout(() => {
      controller.abort();
      resolve({ error: { name: "AbortError", message: "timeout" }, status: 0 });
    }, ms);
  });
  try {
    return await Promise.race([build(controller.signal), timeout]);
  } catch (error) {
    return { error, status: 0 };
  } finally {
    clearTimeout(timer);
  }
}

// The headers a plain fetch to the API sends as the signed-in owner (a cover
// photo's upload: sync.js, doujinshi-entry D20); getSession refreshes the
// session first when it is due.
export async function authHeaders() {
  const { data } = await db.auth.getSession();
  return { apikey: anonKey, Authorization: `Bearer ${data?.session?.access_token ?? anonKey}` };
}

// The session supabase-js keeps in localStorage, or null.
export function storedSession() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY));
  } catch {
    return null;
  }
}

// The `aal` claim of the stored access token, decoded locally and unverified:
// it only decides what this device shows from its own cache, and the server
// still checks aal2 on every read.
function storedAal() {
  const payload = storedSession()?.access_token?.split(".")[1];
  if (!payload) return null;
  try {
    const base64 = payload.replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, "="))).aal;
  } catch {
    return null;
  }
}

// No network: the view the stored session calls for. "offline" means it was
// at aal2, so the app shows its cache without refreshing.
function viewWithoutNetwork() {
  if (!storedSession()) return "signin";
  return storedAal() === "aal2" ? "offline" : "otp";
}

const isNetworkError = (error) =>
  error?.name === "AuthRetryableFetchError" || error?.status === 0;

// The view the session's assurance level calls for, read afresh each time:
// "signin", "otp", "nofactor", "app", or "offline" (no network, and the stored
// session was at aal2). getAuthenticatorAssuranceLevel() decodes the stored
// JWT locally only while it is unexpired; past that it refreshes the token,
// retrying for about 30 s, so with no network the stored session decides.
// Only a definite answer (no session, a refusal) leads to sign-in.
export async function assuranceView() {
  if (navigator.onLine === false) return viewWithoutNetwork();
  const { data, error } = await db.auth.mfa.getAuthenticatorAssuranceLevel();
  if (isNetworkError(error)) return viewWithoutNetwork();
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
  if (view === "app" || view === "offline") return false;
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

// A global sign-out needs the network; when it fails (offline), the session
// is removed from this device alone. IndexedDB is never touched: the outbox
// waits for the next sign-in.
export async function signOut() {
  const { error } = await db.auth.signOut();
  if (!error) return { error };
  return db.auth.signOut({ scope: "local" });
}

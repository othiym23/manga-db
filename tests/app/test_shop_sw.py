"""app/shop/sw.js's install, run in bun (mise's tools; no browser, no stack)
against a stand-in for euterpe's `ts` sidecar, which answers index.html with a
301 to the folder (#260). The stack tests block service workers, so this is
the only test of what the precache stores."""

import json
import shutil
import subprocess
from pathlib import Path

SW_JS = Path(__file__).resolve().parents[2] / "app" / "shop" / "sw.js"

# Runs sw.js with stand-ins for self, caches and fetch; fetch marks index.html's
# response as redirected, as the browser does after following the 301. Prints
# what the install stored: {url: {redirected, body}}.
SCRIPT = """
const scope = "https://shop.test/shop/";
const handlers = {};
const stored = new Map();
globalThis.self = {
  registration: { scope },
  addEventListener: (type, handler) => { handlers[type] = handler; },
  skipWaiting: async () => {},
  clients: { claim: async () => {} },
};
const cache = {
  put: async (request, response) => { stored.set(new URL(request.url, scope).href, response); },
  addAll: async (requests) => {
    for (const request of requests) cache.put(request, await fetch(request));
  },
  match: async (request) => stored.get(new URL(request.url ?? request, scope).href),
};
globalThis.caches = { open: async () => cache, keys: async () => [], delete: async () => true };
globalThis.fetch = async (request) => {
  const url = new URL(request.url ?? request, scope);
  const response = new Response(`body of ${url.pathname}`, { status: 200 });
  if (url.pathname.endsWith("/index.html")) {
    Object.defineProperty(response, "redirected", { value: true });
  }
  return response;
};
globalThis.Request = class extends Request {
  constructor(input, init) { super(new URL(input, scope), init); }
};
(0, eval)(await Bun.file(process.argv[1]).text());
let done;
handlers.install({ waitUntil: (promise) => { done = promise; } });
await done;
const out = {};
for (const [url, response] of stored) {
  out[new URL(url).pathname] = { redirected: response.redirected, body: await response.text() };
}
console.log(JSON.stringify(out));
"""


def test_install_stores_index_without_redirect():
    bun = shutil.which("bun")
    assert bun, "bun is not on PATH (mise.toml pins it)"
    result = subprocess.run(
        [bun, "-e", SCRIPT, str(SW_JS)], capture_output=True, text=True, check=True
    )
    stored = json.loads(result.stdout)
    index = stored["/shop/index.html"]
    assert index == {"redirected": False, "body": "body of /shop/index.html"}
    assert not any(entry["redirected"] for entry in stored.values())

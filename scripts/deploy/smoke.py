"""Smoke test for the deployed stack (spec platform/deployment, "Live smoke
test"; spec platform/api-access).

Signed in at aal2 it checks the owner's reads, isbn_lookup,
circle_or_title_lookup and isolation; it also checks that anon, sign-up,
password-only (aal1) sessions, the doujinshi lookup at aal1, Studio on the
tailnet and SMS factors are all refused, and that the triage page, the
shop app and the desk's 表紙 page are served. natural_sort is checked over the database tunnel. Prints
PASS/FAIL per check; exits 1 if any fails.

Usage: smoke.py --url URL --anon-key KEY --email EMAIL --dsn DSN
       [--otp-command 'op item get manga-megami --otp'] [--skip NAME ...]
       (password from SMOKE_PASSWORD)
"""

import argparse
import os
import shlex
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

import owner_mfa
import psycopg
import requests

TIMEOUT = 20
KNOWN_ISBN = "9784088820798"


class CheckFailed(Exception):
    pass


@dataclass
class Context:
    base_url: str
    anon_key: str
    email: str
    password: str
    otp: Callable[[], str]
    sql: Callable[[str], object]
    _tokens: dict = field(default_factory=dict)

    def token(self, level: str) -> str:
        """An access token: 'anon', 'aal1' or 'aal2' (signed in once each)."""
        if level == "anon":
            return self.anon_key
        if level not in self._tokens:
            if level == "aal1":
                session = owner_mfa.sign_in(
                    self.base_url, self.anon_key, self.email, self.password
                )
            else:
                session = owner_mfa.sign_in_aal2(
                    self.base_url, self.anon_key, self.email, self.password, self.otp()
                )
            self._tokens[level] = session["access_token"]
        return self._tokens[level]

    def request(self, method: str, path: str, level: str, **kw) -> requests.Response:
        headers = {
            "apikey": self.anon_key,
            "Authorization": f"Bearer {self.token(level)}",
        }
        with requests.Session() as s:
            return s.request(
                method, f"{self.base_url}{path}", headers=headers, timeout=TIMEOUT, **kw
            )


def _refused(r: requests.Response, what: str) -> None:
    # A refusal is a 4xx; a 5xx is a broken service, not a refusal (issue #109).
    if not 400 <= r.status_code < 500:
        raise CheckFailed(f"{what} returned {r.status_code}, expected a refusal")


def _ok(r: requests.Response, what: str) -> None:
    if not r.ok:
        raise CheckFailed(f"{what} returned {r.status_code}: {r.text[:200]}")


def anon_cannot_read(ctx: Context) -> None:
    _refused(
        ctx.request("GET", "/rest/v1/体現形", "anon", params={"limit": 1}), "anon read"
    )


def signup_refused(ctx: Context) -> None:
    r = ctx.request(
        "POST",
        "/auth/v1/signup",
        "anon",
        json={"email": "smoke-signup@example.invalid", "password": "smoke-signup-pw-1"},
    )
    _refused(r, "sign-up")


def aal1_cannot_read(ctx: Context) -> None:
    _refused(
        ctx.request("GET", "/rest/v1/体現形", "aal1", params={"limit": 1}), "aal1 read"
    )


def aal2_reads_purchase_list(ctx: Context) -> None:
    _ok(
        ctx.request("GET", "/rest/v1/purchase_list", "aal2", params={"limit": 1}),
        "purchase_list",
    )


def aal2_runs_isbn_lookup(ctx: Context) -> None:
    r = ctx.request(
        "POST", "/rest/v1/rpc/isbn_lookup", "aal2", json={"isbn": KNOWN_ISBN}
    )
    _ok(r, "isbn_lookup")
    if not isinstance(r.json(), list):
        raise CheckFailed(f"isbn_lookup returned {r.text[:200]}")


def aal2_runs_circle_or_title_lookup(ctx: Context) -> None:
    # The doujinshi lookup (change doujinshi): a query no title matches.
    r = ctx.request(
        "POST",
        "/rest/v1/rpc/circle_or_title_lookup",
        "aal2",
        json={"query": "zzz-smoke"},
    )
    _ok(r, "circle_or_title_lookup")
    if not isinstance(r.json(), list):
        raise CheckFailed(f"circle_or_title_lookup returned {r.text[:200]}")


def aal1_cannot_run_circle_or_title_lookup(ctx: Context) -> None:
    _refused(
        ctx.request(
            "POST",
            "/rest/v1/rpc/circle_or_title_lookup",
            "aal1",
            json={"query": "zzz-smoke"},
        ),
        "aal1 circle_or_title_lookup",
    )


def requests_serializable(ctx: Context) -> None:
    r = ctx.request("POST", "/rest/v1/rpc/transaction_isolation", "aal2", json={})
    _ok(r, "transaction_isolation")
    if r.json() != "serializable":
        raise CheckFailed(f"isolation is {r.json()!r}")


def natural_sort(ctx: Context) -> None:
    if ctx.sql("SELECT '25.2' < '25.10' COLLATE natural_sort") is not True:
        raise CheckFailed("natural_sort does not order 25.2 before 25.10")


def studio_not_on_tailnet(ctx: Context) -> None:
    # The API listener answers every unrouted path with a plain 404
    # (trim_envoy.NOT_FOUND). Studio sits behind basic auth, so a leaked route
    # would answer 401 (or a redirect, or 200): anything but 404 fails.
    r = ctx.request("GET", "/project/default", "anon", allow_redirects=False)
    if r.status_code != 404 or "basic" in r.headers.get("WWW-Authenticate", "").lower():
        raise CheckFailed(
            f"/project/default answered {r.status_code} on the tailnet hostname, expected 404"
        )


def sms_factor_refused(ctx: Context) -> None:
    r = ctx.request(
        "POST",
        "/auth/v1/factors",
        "aal1",
        json={"factor_type": "phone", "phone": "+15555550100"},
    )
    _refused(r, "phone factor enrollment")


CREDIT = (
    "Uses the NDL Search API (国立国会図書館サーチ). Forthcoming-book data from "
    "出版情報登録センター (JPRO)."
)


def triage_page_served(ctx: Context) -> None:
    # /triage/ is the moved page (unified-app D6, D17): it sends a browser tab
    # to /shop/#triage and loads no config.js. 新刊 itself is the shop's
    # triage.js, and the one install is the shop's manifest, whose icons must
    # be served (#318). Tailscale Serve's file handler is read from source,
    # not seen live, so check the Content-Types too (a module script needs a
    # JavaScript type).
    with requests.Session() as s:
        # Without the slash Tailscale Serve answers 302 to /triage/; a 200
        # would be index.html served there, with broken relative links.
        bare = s.get(f"{ctx.base_url}/triage", timeout=TIMEOUT, allow_redirects=False)
        where = bare.headers.get("Location")
        if bare.status_code != 302 or where != "/triage/":
            raise CheckFailed(
                f"/triage returned {bare.status_code} (location {where!r}), "
                "expected 302 to /triage/"
            )
        page = s.get(f"{ctx.base_url}/triage/", timeout=TIMEOUT)
        if page.status_code != 200:
            raise CheckFailed(f"/triage/ returned {page.status_code}, expected 200")
        if "/shop/#triage" not in page.text:
            raise CheckFailed("/triage/ does not lead to /shop/#triage")
        if "config.js" in page.text:
            raise CheckFailed("/triage/ names config.js: the old page is served")
        js = s.get(f"{ctx.base_url}/shop/triage.js", timeout=TIMEOUT)
        kind = js.headers.get("Content-Type", "")
        if js.status_code != 200 or not kind.startswith(
            ("text/javascript", "application/javascript")
        ):
            raise CheckFailed(
                f"/shop/triage.js returned {js.status_code} as {kind!r}, "
                "expected 200 as a JavaScript type"
            )
        manifest_url = f"{ctx.base_url}/shop/manifest.json"
        r = s.get(manifest_url, timeout=TIMEOUT)
        kind = r.headers.get("Content-Type", "")
        media = kind.split(";", 1)[0].strip().lower()
        try:
            manifest = r.json() if r.status_code == 200 else None
        except ValueError:
            manifest = None
        if (
            media not in ("application/json", "application/manifest+json")
            or not isinstance(manifest, dict)
            or manifest.get("name") != "漫画女神"
        ):
            raise CheckFailed(
                f"/shop/manifest.json returned {r.status_code} as {kind!r}, "
                "expected 200 as JSON (application/json or "
                "application/manifest+json) named 漫画女神"
            )
        # The first icon it names; none (or a malformed list) fetches the
        # manifest again, which then fails as not image/png.
        icons = manifest.get("icons")
        first = icons[0] if isinstance(icons, list) and icons else None
        src = first.get("src", "") if isinstance(first, dict) else ""
        icon_url = urljoin(manifest_url, str(src))
        icon = s.get(icon_url, timeout=TIMEOUT)
    icon_path = urlsplit(icon_url).path
    kind = icon.headers.get("Content-Type", "")
    if icon.status_code != 200 or not kind.startswith("image/png"):
        raise CheckFailed(
            f"{icon_path} returned {icon.status_code} as {kind!r}, "
            "expected 200 as image/png"
        )


def shop_app_served(ctx: Context) -> None:
    # The shopping app (app/shop): the page, its service worker, the barcode
    # decoder and config.js. Public files; the data they show is not.
    with requests.Session() as s:
        bare = s.get(f"{ctx.base_url}/shop", timeout=TIMEOUT, allow_redirects=False)
        where = bare.headers.get("Location")
        if bare.status_code != 302 or where != "/shop/":
            raise CheckFailed(
                f"/shop returned {bare.status_code} (location {where!r}), "
                "expected 302 to /shop/"
            )
        for path in ("/shop/", "/shop/sw.js"):
            r = s.get(f"{ctx.base_url}{path}", timeout=TIMEOUT)
            if r.status_code != 200:
                raise CheckFailed(f"{path} returned {r.status_code}, expected 200")
        wasm = s.get(f"{ctx.base_url}/shop/vendor/zxing_reader.wasm", timeout=TIMEOUT)
        config = s.get(f"{ctx.base_url}/shop/config.js", timeout=TIMEOUT)
    # WebAssembly.instantiateStreaming refuses any other Content-Type.
    kind = wasm.headers.get("Content-Type", "")
    if wasm.status_code != 200 or not kind.startswith("application/wasm"):
        raise CheckFailed(
            f"/shop/vendor/zxing_reader.wasm returned {wasm.status_code} "
            f"as {kind!r}, expected 200 as application/wasm"
        )
    # config.js is not in git: compare with the anon key we hold, and never
    # print either.
    if config.status_code != 200:
        raise CheckFailed(
            f"/shop/config.js returned {config.status_code}, expected 200"
        )
    if ctx.anon_key not in config.text:
        raise CheckFailed("/shop/config.js does not contain the anon key")


def desk_page_served(ctx: Context) -> None:
    # The desk's 表紙 page (cover-attach D1; spec platform/deployment, Desktop
    # page served). It loads the shop's config.js, checked above.
    with requests.Session() as s:
        r = s.get(f"{ctx.base_url}/desk/covers/", timeout=TIMEOUT)
    if r.status_code != 200:
        raise CheckFailed(f"/desk/covers/ returned {r.status_code}, expected 200")


Check = tuple[str, Callable[[Context], None]]
CHECKS: list[Check] = [
    ("anon cannot read 体現形", anon_cannot_read),
    ("sign-up refused", signup_refused),
    ("aal1 cannot read 体現形", aal1_cannot_read),
    ("aal2 reads purchase_list", aal2_reads_purchase_list),
    ("aal2 runs isbn_lookup", aal2_runs_isbn_lookup),
    ("aal2 runs circle_or_title_lookup", aal2_runs_circle_or_title_lookup),
    ("aal1 cannot run circle_or_title_lookup", aal1_cannot_run_circle_or_title_lookup),
    ("requests run serializable", requests_serializable),
    ("natural_sort orders 25.2 before 25.10", natural_sort),
    ("studio not served on tailnet", studio_not_on_tailnet),
    ("sms factor refused", sms_factor_refused),
    ("triage page served", triage_page_served),
    ("shop app served", shop_app_served),
    ("desk page served", desk_page_served),
]


def run(ctx: Context, skip: frozenset[str] = frozenset()) -> int:
    failed = 0
    for name, check in CHECKS:
        if name in skip:
            continue
        try:
            check(ctx)
        except (
            CheckFailed,
            requests.RequestException,
            psycopg.Error,
            LookupError,
        ) as e:
            print(f"FAIL {name}: {e}")
            failed += 1
        else:
            print(f"PASS {name}")
    return 1 if failed else 0


def sql_runner(dsn: str) -> Callable[[str], object]:
    def query(q: str) -> object:
        with psycopg.connect(dsn) as conn:
            return conn.execute(q).fetchone()[0]

    return query


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True)
    # The anon key and DSN may come from the environment, since mise echoes a
    # task's command line (and the DSN holds the Postgres password).
    parser.add_argument("--anon-key", default=os.environ.get("SMOKE_ANON_KEY"))
    parser.add_argument("--email", required=True)
    parser.add_argument("--dsn", default=os.environ.get("SMOKE_DSN"))
    parser.add_argument("--otp-command", default="op item get manga-megami --otp")
    parser.add_argument("--skip", action="append", default=[])
    args = parser.parse_args(argv)
    if not args.anon_key or not args.dsn:
        parser.error(
            "--anon-key (or SMOKE_ANON_KEY) and --dsn (or SMOKE_DSN) are required"
        )
    password = os.environ.get("SMOKE_PASSWORD")
    if not password:
        parser.error("SMOKE_PASSWORD is required")

    def otp() -> str:
        return subprocess.run(
            shlex.split(args.otp_command), capture_output=True, text=True, check=True
        ).stdout.strip()

    ctx = Context(
        args.url.rstrip("/"),
        args.anon_key,
        args.email,
        password,
        otp,
        sql_runner(args.dsn),
    )
    return run(ctx, frozenset(args.skip))


if __name__ == "__main__":
    sys.exit(main())

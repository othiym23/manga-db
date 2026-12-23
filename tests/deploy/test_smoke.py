"""The smoke test's logic, against a fake API (spec platform/deployment,
"Live smoke test"). The live run is Task 8's stack test and Task 9."""

import json
from urllib.parse import unquote, urlsplit

import pytest
import requests
import smoke

BASE = "https://manga-megami.example.ts.net"
AAL1, AAL2, ANON = "tok-aal1", "tok-aal2", "anon-key"


def response(status: int, body) -> requests.Response:
    r = requests.Response()
    r.status_code = status
    r._content = json.dumps(body).encode()
    r.headers["Content-Type"] = "application/json"
    return r


MOVED_PAGE = (
    '<p lang="ja">新刊は漫画女神に移りました。</p>'
    '<script>location.replace("/shop/#triage");</script>'
)
MANIFEST = {
    "name": "漫画女神",
    "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"}],
}


def page(status: int, body: str, content_type: str) -> requests.Response:
    r = requests.Response()
    r.status_code = status
    r._content = body.encode()
    r.headers["Content-Type"] = content_type
    return r


class FakeAPI:
    """A healthy deployment; tests override single routes to break it."""

    def __init__(self):
        self.overrides = {}

    def __call__(self, session, method, url, **kw):
        path = unquote(urlsplit(url).path)
        token = (
            (kw.get("headers") or {}).get("Authorization", "").removeprefix("Bearer ")
        )
        key = (method, path, token)
        if key in self.overrides:
            return self.overrides[key]
        return self.default(method, path, token, kw)

    def default(self, method, path, token, kw):
        if path == "/auth/v1/token":
            return response(
                200,
                {
                    "access_token": AAL1,
                    "user": {
                        "factors": [
                            {"id": "f1", "factor_type": "totp", "status": "verified"}
                        ]
                    },
                },
            )
        if path == "/auth/v1/factors/f1/challenge":
            return response(200, {"id": "c1"})
        if path == "/auth/v1/factors/f1/verify":
            return response(200, {"access_token": AAL2})
        if path == "/auth/v1/signup":
            return response(422, {"error_code": "signup_disabled"})
        if path == "/auth/v1/factors":
            return response(422, {"error_code": "mfa_phone_enroll_not_enabled"})
        if path.startswith("/rest/v1/"):
            if token != AAL2:
                return response(401 if token == ANON else 403, {"code": "42501"})
            if path == "/rest/v1/rpc/transaction_isolation":
                return response(200, "serializable")
            return response(200, [])
        if path == "/triage":
            r = page(302, "", "text/html")
            r.headers["Location"] = "/triage/"
            return r
        if path == "/triage/":
            return page(200, MOVED_PAGE, "text/html")
        if path == "/shop/triage.js":
            return page(200, "export {};", "text/javascript; charset=utf-8")
        if path == "/shop/manifest.json":
            # The other accepted type, with a parameter; plain application/json
            # passes too.
            return page(
                200, json.dumps(MANIFEST), "application/manifest+json; charset=utf-8"
            )
        if path == "/shop/icon-192.png":
            return page(200, "\x89PNG", "image/png")
        if path == "/shop":
            r = page(302, "", "text/html")
            r.headers["Location"] = "/shop/"
            return r
        if path == "/shop/":
            return page(200, "<title>漫画女神</title>", "text/html")
        if path == "/shop/sw.js":
            return page(200, "self;", "text/javascript; charset=utf-8")
        if path == "/shop/vendor/zxing_reader.wasm":
            return page(200, "\0asm", "application/wasm")
        if path == "/shop/config.js":
            return page(
                200,
                f'export const anonKey = "{ANON}";\n',
                "text/javascript; charset=utf-8",
            )
        if path == "/desk/covers/":
            return page(200, "<title>表紙</title>", "text/html; charset=utf-8")
        if path == "/project/default":
            return response(404, {})
        raise AssertionError(f"unexpected request {method} {path}")


@pytest.fixture
def api(monkeypatch):
    fake = FakeAPI()
    monkeypatch.setattr(
        requests.Session,
        "request",
        lambda self, method, url, **kw: fake(self, method, url, **kw),
    )
    return fake


@pytest.fixture
def ctx():
    return smoke.Context(
        base_url=BASE,
        anon_key=ANON,
        email="owner@example.invalid",
        password="pw",
        otp=lambda: "123456",
        sql=lambda q: True,
    )


def test_all_pass_exits_zero(api, ctx, capsys):
    assert smoke.run(ctx) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == [f"PASS {name}" for name, _ in smoke.CHECKS]


def test_anon_read_leak_fails(api, ctx, capsys):
    api.overrides[("GET", "/rest/v1/体現形", ANON)] = response(200, [])
    assert smoke.run(ctx) == 1
    assert any(
        line.startswith("FAIL anon cannot read 体現形")
        for line in capsys.readouterr().out.splitlines()
    )


@pytest.mark.parametrize("status", [500, 502, 503])
def test_server_error_is_not_a_refusal(api, ctx, capsys, status):
    # Issue #109: a broken service must not pass the "refused" checks.
    api.overrides[("GET", "/rest/v1/体現形", ANON)] = response(status, {})
    api.overrides[("POST", "/auth/v1/signup", ANON)] = response(status, {})
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL anon cannot read 体現形" in out
    assert "FAIL sign-up refused" in out


def test_aal1_read_leak_fails(api, ctx, capsys):
    api.overrides[("GET", "/rest/v1/体現形", AAL1)] = response(200, [])
    assert smoke.run(ctx) == 1
    assert "FAIL aal1 cannot read 体現形" in capsys.readouterr().out


def test_lookup_refused_at_aal2_fails(api, ctx, capsys):
    api.overrides[("POST", "/rest/v1/rpc/circle_or_title_lookup", AAL2)] = response(
        404, {"code": "PGRST202"}
    )
    assert smoke.run(ctx) == 1
    assert "FAIL aal2 runs circle_or_title_lookup" in capsys.readouterr().out


def test_lookup_leak_at_aal1_fails(api, ctx, capsys):
    api.overrides[("POST", "/rest/v1/rpc/circle_or_title_lookup", AAL1)] = response(
        200, []
    )
    assert smoke.run(ctx) == 1
    assert "FAIL aal1 cannot run circle_or_title_lookup" in capsys.readouterr().out


def test_one_failure_still_runs_rest(api, ctx, capsys):
    api.overrides[("POST", "/auth/v1/signup", ANON)] = response(200, {"id": "x"})
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    for name, _ in smoke.CHECKS:
        assert name in out


def test_skip_omits_a_check(api, ctx, capsys):
    assert smoke.run(ctx, skip=frozenset({"studio not served on tailnet"})) == 0
    assert "studio not served on tailnet" not in capsys.readouterr().out


@pytest.mark.parametrize("status", [200, 301, 401])
def test_studio_answering_on_tailnet_fails(api, ctx, capsys, status):
    # Studio sits behind basic auth: a leak answers 401, not only 200.
    api.overrides[("GET", "/project/default", ANON)] = response(status, {})
    assert smoke.run(ctx) == 1
    assert "FAIL studio not served on tailnet" in capsys.readouterr().out


def test_triage_page_missing_fails(api, ctx, capsys):
    api.overrides[("GET", "/triage/", "")] = page(
        404, "404 page not found", "text/plain"
    )
    assert smoke.run(ctx) == 1
    assert "FAIL triage page served" in capsys.readouterr().out


def test_triage_without_slash_must_redirect(api, ctx, capsys):
    # 200 would be index.html served at /triage, with broken relative links.
    api.overrides[("GET", "/triage", "")] = page(200, "<p>hi</p>", "text/html")
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL triage page served" in out
    assert "/triage" in out


def test_triage_redirect_to_wrong_place_fails(api, ctx, capsys):
    r = page(302, "", "text/html")
    r.headers["Location"] = "/"
    api.overrides[("GET", "/triage", "")] = r
    assert smoke.run(ctx) == 1
    assert "FAIL triage page served" in capsys.readouterr().out


def test_moved_page_without_its_target_fails(api, ctx, capsys):
    api.overrides[("GET", "/triage/", "")] = page(200, "<p>hi</p>", "text/html")
    assert smoke.run(ctx) == 1
    assert "FAIL triage page served" in capsys.readouterr().out


def test_moved_page_naming_config_fails(api, ctx, capsys):
    # The old page, still served: it loads config.js and the anon key.
    api.overrides[("GET", "/triage/", "")] = page(
        200, MOVED_PAGE + '<script src="config.js"></script>', "text/html"
    )
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL triage page served" in out
    assert "config.js" in out


def test_shop_triage_js_wrong_type_fails(api, ctx, capsys):
    api.overrides[("GET", "/shop/triage.js", "")] = page(200, "x", "text/plain")
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL triage page served" in out
    assert "/shop/triage.js" in out


def test_shop_triage_js_application_javascript_passes(api, ctx, capsys):
    api.overrides[("GET", "/shop/triage.js", "")] = page(
        200, "x", "application/javascript"
    )
    assert smoke.run(ctx) == 0


def test_shop_manifest_other_name_fails(api, ctx, capsys):
    api.overrides[("GET", "/shop/manifest.json", "")] = page(
        200, json.dumps({**MANIFEST, "name": "新刊"}), "application/json"
    )
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL triage page served" in out
    assert "/shop/manifest.json" in out


def test_shop_manifest_not_json_type_fails(api, ctx, capsys):
    api.overrides[("GET", "/shop/manifest.json", "")] = page(
        200, json.dumps(MANIFEST), "text/plain; charset=utf-8"
    )
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL triage page served" in out
    assert "/shop/manifest.json" in out


def test_shop_manifest_icon_missing_fails(api, ctx, capsys):
    # #318: the manifest named icons the deployment did not serve.
    api.overrides[("GET", "/shop/icon-192.png", "")] = page(
        404, "404 page not found", "text/plain"
    )
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL triage page served" in out
    assert "/shop/icon-192.png" in out


def test_shop_app_served(api, ctx, capsys):
    assert smoke.run(ctx) == 0
    assert "PASS shop app served" in capsys.readouterr().out


def test_shop_wasm_type(api, ctx, capsys):
    # The decoder is fetched with instantiateStreaming, which refuses any
    # type but application/wasm.
    api.overrides[("GET", "/shop/vendor/zxing_reader.wasm", "")] = page(
        200, "\0asm", "application/octet-stream"
    )
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL shop app served" in out
    assert "/shop/vendor/zxing_reader.wasm" in out


def test_shop_missing_fails(api, ctx, capsys):
    api.overrides[("GET", "/shop/", "")] = page(404, "404 page not found", "text/plain")
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL shop app served" in out
    assert "/shop/" in out


def test_shop_without_slash_must_redirect(api, ctx, capsys):
    api.overrides[("GET", "/shop", "")] = page(200, "<p>hi</p>", "text/html")
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL shop app served" in out
    assert "/shop " in out


def test_shop_config_without_key_fails(api, ctx, capsys):
    api.overrides[("GET", "/shop/config.js", "")] = page(
        200, 'export const anonKey = "";\n', "text/javascript"
    )
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL shop app served" in out
    assert "/shop/config.js" in out
    assert ANON not in out


def test_desk_missing_fails(api, ctx, capsys):
    # spec platform/deployment: Desktop page missing fails the smoke test.
    api.overrides[("GET", "/desk/covers/", "")] = page(
        404, "404 page not found", "text/plain"
    )
    assert smoke.run(ctx) == 1
    out = capsys.readouterr().out
    assert "FAIL desk page served" in out
    assert "/desk/covers/" in out


def test_check_names():
    assert [name for name, _ in smoke.CHECKS] == [
        "anon cannot read 体現形",
        "sign-up refused",
        "aal1 cannot read 体現形",
        "aal2 reads purchase_list",
        "aal2 runs isbn_lookup",
        "aal2 runs circle_or_title_lookup",
        "aal1 cannot run circle_or_title_lookup",
        "requests run serializable",
        "natural_sort orders 25.2 before 25.10",
        "studio not served on tailnet",
        "sms factor refused",
        "triage page served",
        "shop app served",
        "desk page served",
    ]


def test_main_reads_dsn_and_anon_key_from_env(monkeypatch):
    # mise echoes a task's command line, so secrets go in the environment.
    seen = {}

    def fake_run(ctx, skip=frozenset()):
        seen["anon_key"] = ctx.anon_key
        return 0

    monkeypatch.setattr(smoke, "run", fake_run)
    monkeypatch.setattr(smoke, "sql_runner", lambda dsn: seen.setdefault("dsn", dsn))
    monkeypatch.setenv("SMOKE_PASSWORD", "pw")
    monkeypatch.setenv("SMOKE_DSN", "postgresql://x")
    monkeypatch.setenv("SMOKE_ANON_KEY", "anon.key")
    assert smoke.main(["--url", "https://h", "--email", "o@example.invalid"]) == 0
    assert seen == {"dsn": "postgresql://x", "anon_key": "anon.key"}

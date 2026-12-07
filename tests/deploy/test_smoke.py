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


def test_aal1_read_leak_fails(api, ctx, capsys):
    api.overrides[("GET", "/rest/v1/体現形", AAL1)] = response(200, [])
    assert smoke.run(ctx) == 1
    assert "FAIL aal1 cannot read 体現形" in capsys.readouterr().out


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


def test_check_names():
    assert [name for name, _ in smoke.CHECKS] == [
        "anon cannot read 体現形",
        "sign-up refused",
        "aal1 cannot read 体現形",
        "aal2 reads purchase_list",
        "aal2 runs isbn_lookup",
        "requests run serializable",
        "natural_sort orders 25.2 before 25.10",
        "studio not served on tailnet",
        "sms factor refused",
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

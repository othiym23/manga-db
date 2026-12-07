"""gen_keys makes the stack's JWT secret and its anon and service keys."""

import base64
import hashlib
import hmac
import json
import time

import gen_keys


def decode(token: str, secret: str) -> dict:
    header, payload, signature = token.split(".")
    expected = hmac.new(
        secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256
    ).digest()
    pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
    assert base64.urlsafe_b64decode(pad(signature)) == expected
    assert json.loads(base64.urlsafe_b64decode(pad(header))) == {
        "alg": "HS256",
        "typ": "JWT",
    }
    return json.loads(base64.urlsafe_b64decode(pad(payload)))


def test_keys_are_signed_with_the_secret():
    keys = gen_keys.generate()
    assert len(keys["JWT_SECRET"]) >= 40
    anon = decode(keys["ANON_KEY"], keys["JWT_SECRET"])
    service = decode(keys["SERVICE_ROLE_KEY"], keys["JWT_SECRET"])
    assert anon["role"] == "anon" and service["role"] == "service_role"
    assert anon["iss"] == "supabase"
    assert anon["exp"] > time.time() + 9 * 365 * 86400


def test_secrets_differ_between_runs():
    assert gen_keys.generate()["JWT_SECRET"] != gen_keys.generate()["JWT_SECRET"]


def test_main_prints_env_lines(capsys):
    assert gen_keys.main([]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert {line.split("=", 1)[0] for line in lines} >= {
        "JWT_SECRET",
        "ANON_KEY",
        "SERVICE_ROLE_KEY",
        "POSTGRES_PASSWORD",
        "DASHBOARD_PASSWORD",
        "PG_META_CRYPTO_KEY",
    }

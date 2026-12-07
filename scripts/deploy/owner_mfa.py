"""Sign in to 漫画女神's Auth (GoTrue) and enroll or verify a TOTP factor.

Run once after the owner's account is created (deploy/README.md): it signs in,
enrolls a TOTP factor, prints the otpauth:// URI to add to 1Password, then
asks for a code to verify the factor. The smoke test reuses sign_in() and
sign_in_aal2().

Usage: owner_mfa.py --url URL --anon-key KEY --email EMAIL
       (password from OWNER_PASSWORD, or prompted)
"""

import argparse
import getpass
import os
import sys

import requests

TIMEOUT = 20


def _post(
    base_url: str, anon_key: str, path: str, body: dict, token: str | None = None
):
    headers = {"apikey": anon_key, "Authorization": f"Bearer {token or anon_key}"}
    with requests.Session() as s:
        return s.request(
            "POST",
            f"{base_url}/auth/v1{path}",
            json=body,
            headers=headers,
            timeout=TIMEOUT,
        )


def sign_in(base_url: str, anon_key: str, email: str, password: str) -> dict:
    """Password sign-in; the session is aal1. Raises on refusal."""
    r = _post(
        base_url,
        anon_key,
        "/token?grant_type=password",
        {"email": email, "password": password},
    )
    r.raise_for_status()
    return r.json()


def verified_totp(session: dict) -> str:
    """The id of the user's verified TOTP factor."""
    for f in session.get("user", {}).get("factors") or []:
        if f.get("factor_type") == "totp" and f.get("status") == "verified":
            return f["id"]
    raise LookupError("no verified TOTP factor; run owner_mfa.py first")


def verify(base_url: str, anon_key: str, token: str, factor_id: str, code: str) -> dict:
    """Challenge and verify a factor; returns the aal2 session."""
    r = _post(base_url, anon_key, f"/factors/{factor_id}/challenge", {}, token)
    r.raise_for_status()
    r = _post(
        base_url,
        anon_key,
        f"/factors/{factor_id}/verify",
        {"challenge_id": r.json()["id"], "code": code},
        token,
    )
    r.raise_for_status()
    return r.json()


def sign_in_aal2(
    base_url: str, anon_key: str, email: str, password: str, code: str
) -> dict:
    session = sign_in(base_url, anon_key, email, password)
    return verify(
        base_url, anon_key, session["access_token"], verified_totp(session), code
    )


def enroll(base_url: str, anon_key: str, email: str, password: str) -> tuple[str, str]:
    """Enroll a TOTP factor; returns (factor_id, otpauth_uri)."""
    token = sign_in(base_url, anon_key, email, password)["access_token"]
    r = _post(
        base_url,
        anon_key,
        "/factors",
        {"factor_type": "totp", "friendly_name": "1Password"},
        token,
    )
    r.raise_for_status()
    body = r.json()
    return body["id"], body["totp"]["uri"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True)
    parser.add_argument("--anon-key", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args(argv)
    password = os.environ.get("OWNER_PASSWORD") or getpass.getpass("Password: ")

    factor_id, uri = enroll(args.url, args.anon_key, args.email, password)
    print("Add this to the 1Password item's one-time password field:")
    print(uri)
    code = input("Code from 1Password: ").strip()
    token = sign_in(args.url, args.anon_key, args.email, password)["access_token"]
    verify(args.url, args.anon_key, token, factor_id, code)
    print("TOTP factor verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

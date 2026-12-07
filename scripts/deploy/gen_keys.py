"""Generate the stack's secrets as .env lines (design: Secrets).

JWT_SECRET signs ANON_KEY and SERVICE_ROLE_KEY (HS256, iss supabase, valid 10
years), as upstream Supabase's legacy keys do. The other values are random
passwords and keys. Print once into euterpe's root-only .env; never commit.
Standard library only.
"""

import base64
import hashlib
import hmac
import json
import secrets
import sys
import time

TEN_YEARS = 10 * 365 * 86400


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def sign(payload: dict, secret: str) -> str:
    header = _b64(
        json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode()
    )
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    signature = hmac.new(secret.encode(), f"{header}.{body}".encode(), hashlib.sha256)
    return f"{header}.{body}.{_b64(signature.digest())}"


def generate() -> dict[str, str]:
    secret = secrets.token_urlsafe(48)
    now = int(time.time())
    claims = {"iss": "supabase", "iat": now, "exp": now + TEN_YEARS}
    return {
        "JWT_SECRET": secret,
        "ANON_KEY": sign({**claims, "role": "anon"}, secret),
        "SERVICE_ROLE_KEY": sign({**claims, "role": "service_role"}, secret),
        "POSTGRES_PASSWORD": secrets.token_urlsafe(32),
        "DASHBOARD_PASSWORD": secrets.token_urlsafe(24),
        "PG_META_CRYPTO_KEY": secrets.token_urlsafe(32),
        "S3_PROTOCOL_ACCESS_KEY_ID": secrets.token_hex(16),
        "S3_PROTOCOL_ACCESS_KEY_SECRET": secrets.token_hex(32),
    }


def main(argv: list[str]) -> int:
    for name, value in generate().items():
        print(f"{name}={value}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

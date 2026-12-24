"""Images in Supabase Storage: download an Airtable attachment, address it by
content, upload it through the Storage API with the service key.

Importing this module reads nothing from the environment. The credentials are
passed in by main().

Live replies of the local stack (storage-api behind kong at /storage/v1,
checked 2026-12-07; the service key as apikey and bearer), against a private
bucket:

- HEAD  object/<bucket>/<path>, object there:   200, Content-Type of the object.
- HEAD  object/<bucket>/<path>, object missing: 400 with an empty body (HEAD
  has no body; the 404 is only in the JSON of a GET). A missing bucket and a
  rejected key answer 400 as well, so HEAD says only "there" (200) or "not
  there" (400, 404).
- POST  object/<bucket>/<path>, new:            200 {"Key": "<bucket>/<path>",
  "Id": ..., "version": ...}.
- POST  the same path again, x-upsert false:    HTTP 400, JSON
  {"statusCode": "409", "error": "Duplicate",
  "message": "The resource already exists", "code": "KeyAlreadyExists"}.
- GET   bucket/<bucket> (preflight), service key: 200 {"id": "cover_image",
  "name": ..., "public": false, ...}. A missing bucket: HTTP 400, JSON
  statusCode "404" (code NoSuchBucket). A rejected key: HTTP 400, JSON
  statusCode "403" (code AccessDenied, "Invalid Compact JWS").
- POST  to a missing bucket:                    HTTP 400, JSON statusCode "404",
  code NoSuchBucket.

Paths are content-addressed, so a duplicate holds the same bytes and counts as
success.
"""

import hashlib
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from report import Kind, Report

# scripts/deploy holds the bucket names; the loaders run as `python scripts/load`.
sys.path.append(str(Path(__file__).resolve().parents[1] / "deploy"))
from storage_buckets import BUCKETS as BUCKETS  # noqa: E402
from storage_buckets import TABLE_BUCKET as TABLE_BUCKET  # noqa: E402

# Allowed MIME types per target table, as each table's CHECK allows.
RASTER = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
ALLOWED: dict[str, dict[str, str]] = {
    "書影": RASTER,
    "同人誌_書影": RASTER,
    "結合商標": RASTER | {"image/svg+xml": "svg"},
}
EXTENSIONS = RASTER | {"image/svg+xml": "svg"}

TIMEOUT = 60


def object_path(row_id: int, data: bytes, mime: str) -> str:
    """<row id>/<sha256 of the file>.<ext>."""
    return f"{row_id}/{hashlib.sha256(data).hexdigest()}.{EXTENSIONS[mime]}"


ATTEMPTS = 3
BACKOFF = 1.0  # seconds; doubled after each failed attempt


def download(
    url: str,
    attempts: int = ATTEMPTS,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[bytes, str]:
    """The bytes at url and the MIME type the server states for them.

    Connection errors, timeouts and 5xx are retried (up to `attempts` tries,
    sleeping BACKOFF, 2 x BACKOFF, ...); a 4xx is not. `attempts` must be at
    least 1: there is no download without a try (issue #153)."""
    if attempts < 1:
        raise ValueError(f"attempts must be at least 1, not {attempts}")
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(url, timeout=TIMEOUT)
            if response.status_code >= 500:
                response.raise_for_status()
            break
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as err:
            retryable = not isinstance(err, requests.HTTPError) or (
                err.response is not None and err.response.status_code >= 500
            )
            if not retryable or attempt == attempts:
                raise
            sleep(BACKOFF * 2 ** (attempt - 1))
    response.raise_for_status()
    mime = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
    return response.content, mime


def _already_exists(response: requests.Response) -> bool:
    if response.status_code == 409:
        return True
    try:
        body = response.json()
    except ValueError:
        return False
    return isinstance(body, dict) and str(body.get("statusCode")) == "409"


class Uploader:
    """The Storage API of one project, with the service key."""

    def __init__(
        self,
        base_url: str,
        service_key: str,
        session: requests.Session | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._key = service_key
        self.session = session or requests.Session()

    def _url(self, bucket: str, path: str) -> str:
        return f"{self.base_url}/object/{bucket}/{path}"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key}", "apikey": self._key}

    def check_bucket(self, bucket: str) -> None:
        """Raise RuntimeError (no key in it) unless the key can read the bucket."""
        response = self.session.get(
            f"{self.base_url}/bucket/{bucket}", headers=self._headers(), timeout=TIMEOUT
        )
        if response.status_code == 200:
            return
        try:
            body = response.json()
            why = f" ({body.get('error')})" if isinstance(body, dict) else ""
        except ValueError:
            why = ""
        raise RuntimeError(f"Storage bucket {bucket}: HTTP {response.status_code}{why}")

    def exists(self, bucket: str, path: str) -> bool:
        response = self.session.head(
            self._url(bucket, path), headers=self._headers(), timeout=TIMEOUT
        )
        if response.status_code == 200:
            return True
        if response.status_code in (400, 404):
            return False
        raise RuntimeError(f"Storage HEAD {bucket}: HTTP {response.status_code}")

    def upload(self, bucket: str, path: str, data: bytes, mime: str) -> None:
        response = self.session.post(
            self._url(bucket, path),
            headers={**self._headers(), "Content-Type": mime, "x-upsert": "false"},
            data=data,
            timeout=TIMEOUT,
        )
        if response.ok or _already_exists(response):
            return
        # The body never holds the key; it may say why (bucket, size, MIME).
        raise RuntimeError(
            f"Storage upload to {bucket} failed: HTTP {response.status_code} "
            f"{response.text[:200]}"
        )


@dataclass(frozen=True)
class Stored:
    """One attachment, uploaded or already there."""

    path: str
    mime: str
    index: int  # position in the Airtable attachment list


@dataclass
class Images:
    """What a step needs to store attachments: the uploader and, in tests,
    a stand-in for the downloader."""

    uploader: Uploader
    fetch: Callable[[str], tuple[bytes, str]] | None = None  # default: download

    def store(
        self,
        table: str,
        row_id: int,
        attachments: list[dict[str, Any]],
        report: Report,
        source_table: str,
        record: str,
    ) -> list[Stored]:
        """Download, address and upload each attachment of one record, in
        Airtable's order. An attachment of another MIME type, or one that
        cannot be fetched or uploaded, is SKIPPED; the others still load.
        Two attachments with the same bytes give one entry (the first),
        whatever their MIME types: the row part is the sha alone (#137)."""
        out: list[Stored] = []
        bucket = TABLE_BUCKET[table]
        allowed = ALLOWED[table]
        target = table
        seen: set[str] = set()
        for index, attachment in enumerate(attachments):
            name = attachment.get("filename", f"attachment {index}")
            stated = (attachment.get("type") or "").lower()
            if stated and stated not in allowed:
                report.add(
                    Kind.SKIPPED, source_table, record, target, f"{name}: MIME {stated}"
                )
                continue
            try:
                data, served = (self.fetch or download)(attachment["url"])
                mime = stated or served
                if mime not in allowed:
                    report.add(
                        Kind.SKIPPED,
                        source_table,
                        record,
                        target,
                        f"{name}: MIME {mime or 'unknown'}",
                    )
                    continue
                path = object_path(row_id, data, mime)
                if sha(path) not in seen and not self.uploader.exists(bucket, path):
                    self.uploader.upload(bucket, path, data, mime)
            except (requests.RequestException, RuntimeError, KeyError) as err:
                # A RuntimeError's text is ours and holds no key; a requests
                # error's text holds the signed Airtable URL: type name only.
                why = str(err) if isinstance(err, RuntimeError) else type(err).__name__
                report.add(Kind.SKIPPED, source_table, record, target, f"{name}: {why}")
                continue
            if sha(path) not in seen:
                seen.add(sha(path))
                out.append(Stored(path, mime, index))
        return out


def sha(path: str) -> str:
    """The sha256 part of an object path, the ledger part of its row."""
    return path.rsplit("/", 1)[1].split(".")[0]


def main_cover(candidate: str | None, other_main: bool) -> str | None:
    """The path to insert as main cover, or None. A 体現形 that has a main row
    other than the candidate keeps it; the owner switches it in the app."""
    return None if other_main else candidate


def assign_orders(paths: list[str], existing: dict[str, int]) -> dict[str, int]:
    """display_order per path: a mark already stored keeps its order, a new
    one gets the series' current max + 1 (0 if it has none), in list order."""
    orders = dict(existing)
    for path in paths:
        if path not in orders:
            orders[path] = max(orders.values(), default=-1) + 1
    return {p: orders[p] for p in paths}

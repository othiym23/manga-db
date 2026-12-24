"""storage.py with a fake requests session and a fake downloader: no network,
no database. The live reply shapes are in storage.py's docstring and checked
by the stack tests."""

import hashlib

import pytest

import storage
from report import Kind, Report

JPEG = b"\xff\xd8\xff\xe0jpeg"


class Reply:
    def __init__(self, status, body=None, text=""):
        self.status_code = status
        self.ok = status < 400
        self._body = body
        self.text = text

    def json(self):
        if self._body is None:
            raise ValueError("no JSON")
        return self._body


class Session:
    def __init__(self, head=200, post=None):
        self.head_status = head
        self.post_reply = post or Reply(200, {"Key": "cover_image/x"})
        self.calls = []
        self.get_reply = Reply(200, {"id": "cover_image"})

    def head(self, url, headers, timeout):
        self.calls.append(("HEAD", url, headers))
        return Reply(self.head_status)

    def get(self, url, headers, timeout):
        self.calls.append(("GET", url, headers))
        return self.get_reply

    def post(self, url, headers, data, timeout):
        self.calls.append(("POST", url, headers, data))
        return self.post_reply


def test_object_path_is_content_addressed():
    digest = hashlib.sha256(JPEG).hexdigest()
    assert storage.object_path(7, JPEG, "image/jpeg") == f"7/{digest}.jpg"
    assert storage.object_path(7, JPEG, "image/png").endswith(".png")
    assert storage.object_path(7, JPEG, "image/webp").endswith(".webp")
    assert storage.object_path(7, JPEG, "image/jpeg") == storage.object_path(
        7, JPEG, "image/jpeg"
    )
    assert storage.object_path(8, JPEG, "image/jpeg") != storage.object_path(
        7, JPEG, "image/jpeg"
    )


def test_uploader_sends_key_and_never_upserts():
    session = Session()
    up = storage.Uploader("http://h/storage/v1/", "KEY", session)
    up.upload("cover_image", "1/a.jpg", JPEG, "image/jpeg")
    method, url, headers, data = session.calls[0]
    assert (method, url) == ("POST", "http://h/storage/v1/object/cover_image/1/a.jpg")
    assert headers["Authorization"] == "Bearer KEY" and headers["apikey"] == "KEY"
    assert headers["Content-Type"] == "image/jpeg"
    assert headers["x-upsert"] == "false" and data == JPEG


def test_uploader_treats_existing_as_success():
    # Live reply (2026-12-07): HTTP 400 with statusCode "409" in the JSON.
    dup = Reply(
        400,
        {"statusCode": "409", "error": "Duplicate", "code": "KeyAlreadyExists"},
    )
    storage.Uploader("http://h", "K", Session(post=dup)).upload(
        "b", "1/a.jpg", JPEG, "image/jpeg"
    )
    storage.Uploader("http://h", "K", Session(post=Reply(409))).upload(
        "b", "1/a.jpg", JPEG, "image/jpeg"
    )


def test_uploader_raises_on_other_failures_without_the_key():
    bad = Reply(
        400, {"statusCode": "404", "error": "Bucket not found"}, "Bucket not found"
    )
    with pytest.raises(RuntimeError) as err:
        storage.Uploader("http://h", "SECRETKEY", Session(post=bad)).upload(
            "b", "1/a.jpg", JPEG, "image/jpeg"
        )
    assert "SECRETKEY" not in str(err.value)


@pytest.mark.parametrize("status,expected", [(200, True), (400, False), (404, False)])
def test_uploader_exists(status, expected):
    up = storage.Uploader("http://h", "K", Session(head=status))
    assert up.exists("b", "1/a.jpg") is expected


def test_uploader_exists_raises_on_server_error():
    with pytest.raises(RuntimeError):
        storage.Uploader("http://h", "K", Session(head=500)).exists("b", "p")


class Counting:
    def __init__(self, present=()):
        self.present = set(present)
        self.uploads = []

    def exists(self, bucket, path):
        return path in self.present

    def upload(self, bucket, path, data, mime):
        self.uploads.append((bucket, path, mime))
        self.present.add(path)


def images(files, uploader):
    return storage.Images(uploader, fetch=lambda url: files[url])


def att(url, type_="image/jpeg", name="a.jpg"):
    return {"url": url, "type": type_, "filename": name}


def test_store_skips_unsupported_mime_and_keeps_the_rest():
    up = Counting()
    img = images({"u1": (JPEG, "image/jpeg"), "u2": (b"gif", "image/gif")}, up)
    report = Report()
    out = img.store(
        "書影",
        3,
        [att("u2", "image/gif", "x.gif"), att("u1")],
        report,
        "紙単行本",
        "rec1",
    )
    assert [s.index for s in out] == [1]
    assert [i.kind for i in report.items] == [Kind.SKIPPED]
    assert "image/gif" in report.items[0].detail
    assert len(up.uploads) == 1


def test_store_same_bytes_is_one_object():
    up = Counting()
    img = images({"u1": (JPEG, "image/jpeg"), "u2": (JPEG, "image/jpeg")}, up)
    out = img.store("書影", 3, [att("u1"), att("u2")], Report(), "紙単行本", "r")
    assert len(out) == 1 and len(up.uploads) == 1


def test_store_does_not_upload_what_exists():
    path = storage.object_path(3, JPEG, "image/jpeg")
    up = Counting(present=[path])
    img = images({"u1": (JPEG, "image/jpeg")}, up)
    out = img.store("書影", 3, [att("u1")], Report(), "紙単行本", "r")
    assert [s.path for s in out] == [path] and up.uploads == []


def test_store_reports_a_failed_download_and_goes_on():
    import requests

    def fetch(url):
        if url == "bad":
            raise requests.ConnectionError("down")
        return JPEG, "image/jpeg"

    up = Counting()
    report = Report()
    out = storage.Images(up, fetch=fetch).store(
        "書影", 3, [att("bad"), att("ok")], report, "紙単行本", "r"
    )
    assert len(out) == 1
    assert [i.kind for i in report.items] == [Kind.SKIPPED]


def test_same_bytes_under_two_mime_types_give_one_entry():
    # Issue #137: the row part is the sha alone, so both paths would collide.
    up = Counting()
    img = images({"u1": (JPEG, "image/jpeg"), "u2": (JPEG, "image/png")}, up)
    out = img.store(
        "書影",
        3,
        [att("u1"), att("u2", "image/png", "b.png")],
        Report(),
        "紙単行本",
        "r",
    )
    assert [o.mime for o in out] == ["image/jpeg"]
    assert len(up.uploads) == 1


def test_svg_is_allowed_for_marks_only():
    svg = (b"<svg/>", "image/svg+xml")
    up = Counting()
    mark = images({"u": svg}, up).store(
        "結合商標", 3, [att("u", "image/svg+xml", "l.svg")], Report(), "レーベル", "r"
    )
    assert mark[0].path.endswith(".svg") and mark[0].mime == "image/svg+xml"
    report = Report()
    cover = images({"u": svg}, up).store(
        "書影", 3, [att("u", "image/svg+xml", "l.svg")], report, "紙単行本", "r"
    )
    assert cover == [] and [i.kind for i in report.items] == [Kind.SKIPPED]


def test_check_bucket_reports_status_without_the_key():
    up = storage.Uploader("http://h", "SECRETKEY", Session())
    up.check_bucket("cover_image")
    assert up.session.calls[0][1] == "http://h/bucket/cover_image"
    session = Session()
    session.get_reply = Reply(400, {"statusCode": "404", "error": "Bucket not found"})
    with pytest.raises(RuntimeError) as err:
        storage.Uploader("http://h", "SECRETKEY", session).check_bucket("x")
    assert "400" in str(err.value) and "Bucket not found" in str(err.value)
    assert "SECRETKEY" not in str(err.value)


def test_store_skip_detail_carries_storage_error_but_not_urls():
    import requests

    class Failing(Counting):
        def exists(self, bucket, path):
            raise RuntimeError("Storage upload to cover_image failed: HTTP 413")

    report = Report()
    images({"u": (JPEG, "image/jpeg")}, Failing()).store(
        "書影", 3, [att("u")], report, "紙単行本", "r"
    )
    assert "HTTP 413" in report.items[0].detail

    def fetch(url):
        raise requests.ConnectionError("https://dl.airtable.com/signed-SECRET")

    report = Report()
    storage.Images(Counting(), fetch=fetch).store(
        "書影", 3, [att("u")], report, "紙単行本", "r"
    )
    assert "SECRET" not in report.items[0].detail
    assert "ConnectionError" in report.items[0].detail


class FakeResponse:
    def __init__(self, status, content=b"", mime="image/jpeg"):
        self.status_code = status
        self.content = content
        self.headers = {"Content-Type": mime}

    def raise_for_status(self):
        import requests

        if self.status_code >= 400:
            raise requests.HTTPError(response=self)


def _get(monkeypatch, replies):
    calls = []

    def get(url, timeout):
        calls.append(url)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(storage.requests, "get", get)
    return calls


def test_download_retries_connection_errors_and_5xx(monkeypatch):
    import requests

    calls = _get(
        monkeypatch,
        [requests.ConnectionError("x"), FakeResponse(503), FakeResponse(200, JPEG)],
    )
    slept = []
    assert storage.download("u", sleep=slept.append) == (JPEG, "image/jpeg")
    assert len(calls) == 3 and slept == [1.0, 2.0]


def test_download_gives_up_after_three_attempts(monkeypatch):
    import requests

    calls = _get(monkeypatch, [FakeResponse(500)] * 3)
    with pytest.raises(requests.HTTPError):
        storage.download("u", sleep=lambda s: None)
    assert len(calls) == 3


def test_download_with_no_attempts_is_refused(monkeypatch):
    # attempts=0 skipped the loop and read an unbound `response` (issue #153).
    calls = _get(monkeypatch, [FakeResponse(200, JPEG)])
    with pytest.raises(ValueError, match="attempts"):
        storage.download("u", attempts=0, sleep=lambda s: None)
    assert calls == []


def test_download_does_not_retry_4xx(monkeypatch):
    import requests

    calls = _get(monkeypatch, [FakeResponse(404)])
    with pytest.raises(requests.HTTPError):
        storage.download("u", sleep=lambda s: None)
    assert len(calls) == 1


def test_main_cover_goes_to_the_candidate_unless_another_is_main():
    assert storage.main_cover("1/a.jpg", other_main=False) == "1/a.jpg"
    assert storage.main_cover("1/a.jpg", other_main=True) is None
    assert storage.main_cover(None, other_main=False) is None


def test_assign_orders_keeps_stored_and_appends_new():
    assert storage.assign_orders(["a", "b"], {}) == {"a": 0, "b": 1}
    # the first logo was removed from Airtable: b keeps 1, new c follows
    assert storage.assign_orders(["b", "c"], {"a": 0, "b": 1}) == {"b": 1, "c": 2}

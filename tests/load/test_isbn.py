import psycopg
import pytest

import isbn
from isbn import from_urls, is_valid13, isbn10_to_13, normalize

AMAZON = "https://www.amazon.co.jp/dp/4088820797"


def test_amazon_isbn10_becomes_13():
    assert from_urls(AMAZON, None) == ("9784088820798", False)


def test_non_isbn_asin_yields_nothing():
    assert from_urls(
        "https://www.amazon.co.jp/dp/B0ABCDEFGH", "https://example.jp/book/1"
    ) == (None, False)


def test_conflicting_urls():
    assert from_urls(AMAZON, "https://example.jp/9784088854083") == (None, True)


def test_publisher_url_isbn13():
    assert from_urls(None, "https://example.jp/book/978-4-08-882079-8/") == (
        "9784088820798",
        False,
    )


def test_publisher_url_skips_invalid_candidate():
    url = "https://example.jp/9784088820799/x?id=9784088820798"
    assert from_urls(None, url) == ("9784088820798", False)


def test_agreeing_urls():
    assert from_urls(AMAZON, "https://example.jp/9784088820798") == (
        "9784088820798",
        False,
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://www.amazon.co.jp/gp/product/4088820797",
        "https://www.amazon.co.jp/gp/product/4088820797?ie=UTF8",
        "https://www.amazon.co.jp/%E6%BC%AB%E7%94%BB/dp/4088820797/ref=sr_1_1?k=x",
        "https://www.amazon.co.jp/dp/4088820797#reviews",
    ],
)
def test_amazon_shapes(url):
    assert from_urls(url, None) == ("9784088820798", False)


def test_amazon_bad_checksum_and_none():
    assert from_urls("https://www.amazon.co.jp/dp/4088820798", None) == (None, False)
    assert from_urls(None, None) == (None, False)
    assert from_urls("", "") == (None, False)


def test_isbn10_to_13_and_validity():
    assert isbn10_to_13("4088820797") == "9784088820798"
    assert isbn10_to_13("080442957X") == "9780804429573"
    assert is_valid13("9784088820798")
    assert not is_valid13("9784088820799")
    assert not is_valid13("978408882079")


def test_normalize_rejects_invalid():
    assert normalize("not an isbn") is None
    assert normalize("9784088820799") is None
    assert normalize("") is None


def test_module_is_pure():
    assert not hasattr(isbn, "os")


@pytest.mark.docker
def test_normalize_matches_database(migrated_db):
    with psycopg.connect(migrated_db) as conn:
        for raw in [
            "978-4-08-882079-8",
            "ISBN978-4-08-882079-8",
            "４０８８８２０７９７",
            "4088820797",
        ]:
            got = normalize(raw)
            assert got == "9784088820798"
            if raw.startswith("ISBN"):
                continue  # issue #22: the database raises 22023 for the prefix
            row = conn.execute("SELECT isbn_normalize(%s)", (raw,)).fetchone()
            assert got == row[0]

"""OAI-PMH ListRecords parsing; fixtures are trimmed live captures
(tests/discover/fixtures/README.md). Nothing here calls NDL."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import oai
import pytest

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE = FIXTURES / "oai-jpro-book-page.xml"
LAST = FIXTURES / "oai-jpro-book-last-page.xml"


def test_parse_first_page():
    page = oai.parse_oai(FIXTURE.read_bytes())
    r = next(r for r in page.records if "魔王" in r.title)
    assert r.title == "貧乏家族の長男はやがて『魔王』に成り上がる 1"
    assert r.issued == "2027-01-10"
    assert r.record_id == "oai:ndlsearch.ndl.go.jp:R100000137-I9784049525755"
    assert r.isbns == frozenset({"9784049525755"})
    assert "ＫＡＤＯＫＡＷＡ" in r.publisher
    assert page.complete_list_size == 1140
    assert page.token  # non-empty
    assert page.response_date == datetime(2026, 12, 13, 13, 44, 42, tzinfo=UTC)


def test_publisher_names_joined_without_repeats():
    page = oai.parse_oai(FIXTURE.read_bytes())
    r = next(r for r in page.records if "魔王" in r.title)
    assert r.publisher == "ＫＡＤＯＫＡＷＡ"  # listed twice by NDL


def test_volume_and_edition():
    page = oai.parse_oai(FIXTURE.read_bytes())
    by_isbn = {next(iter(r.isbns)): r for r in page.records}
    assert by_isbn["9784098550913"].volume == "３"
    assert by_isbn["9784049525755"].volume is None
    assert by_isbn["9784798078069"].edition == "'27年版"
    assert by_isbn["9784049525755"].edition is None


def test_deleted_record_dropped():
    page = oai.parse_oai(FIXTURE.read_bytes())
    assert b'status="deleted"' in FIXTURE.read_bytes()
    assert len(page.records) == 3  # four <record> elements, one deleted


def test_last_page_has_no_token():
    page = oai.parse_oai(LAST.read_bytes())
    assert page.token is None
    assert page.complete_list_size == 1140
    assert len(page.records) == 2


def test_record_without_valid_isbn_keeps_empty_set():
    xml = (
        FIXTURE.read_bytes()
        .decode()
        .replace(
            '<dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">9784049525755',
            '<dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">1234567890123',
        )
    )
    page = oai.parse_oai(xml.encode())
    r = next(r for r in page.records if "魔王" in r.title)
    assert r.isbns == frozenset()


def test_list_params_formats_utc_seconds():
    assert oai.list_params(datetime(2026, 12, 13, 18, 30, tzinfo=UTC), None) == {
        "verb": "ListRecords",
        "metadataPrefix": "dcndl",
        "set": "jpro-book",
        "from": "2026-12-13T18:30:00Z",
    }


def test_list_params_with_until_converts_to_utc():
    jst = timezone(timedelta(hours=9))
    p = oai.list_params(
        datetime(2026, 12, 13, 18, 30, tzinfo=UTC),
        datetime(2026, 12, 14, 9, 0, 5, tzinfo=jst),
    )
    assert p["until"] == "2026-12-14T00:00:05Z"


def test_resume_params_carry_only_the_token():
    assert oai.resume_params("abc") == {"verb": "ListRecords", "resumptionToken": "abc"}


def _error_reply(code: str, text: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">'
        "<responseDate>2026-12-13T13:44:42Z</responseDate>"
        '<request verb="ListRecords">https://ndlsearch.ndl.go.jp/api/oaipmh</request>'
        f'<error code="{code}">{text}</error></OAI-PMH>'
    ).encode()


def test_no_records_match_is_empty_page():
    page = oai.parse_oai(_error_reply("noRecordsMatch", "no records"))
    assert page.records == []
    assert page.token is None
    assert page.complete_list_size == 0
    assert page.response_date == datetime(2026, 12, 13, 13, 44, 42, tzinfo=UTC)


def test_other_oai_error_raises():
    with pytest.raises(oai.OaiError) as exc:
        oai.parse_oai(_error_reply("badResumptionToken", "expired"))
    assert exc.value.code == "badResumptionToken"
    assert exc.value.message == "expired"

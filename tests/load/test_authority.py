"""NDL SRU reply parsing (Task 10). The fixture is a live reply, see authority.py."""

import authority
from authority import Agent
from conftest import REPO

FIXTURE = REPO / "tests" / "load" / "fixtures" / "sru_isbn_9784591151662.xml"


def reply() -> bytes:
    return FIXTURE.read_bytes()


def test_sru_endpoint():
    assert authority.SRU == "https://ndlsearch.ndl.go.jp/api/sru"


def test_parse_fixture_gives_both_creators():
    assert authority.parse(reply()) == [
        [
            Agent("00190555", "深沢, 美潮", "フカザワ, ミシオ"),
            Agent("00960195", "山田, J太", "ヤマダ, Jタ"),
        ]
    ]


def test_agent_without_about_is_dropped():
    xml = reply().replace(
        b'<foaf:Agent rdf:about="http://id.ndl.go.jp/auth/entity/00960195">',
        b"<foaf:Agent>",
    )
    assert authority.parse(xml) == [
        [Agent("00190555", "深沢, 美潮", "フカザワ, ミシオ")]
    ]


def test_agent_with_other_uri_is_dropped():
    xml = reply().replace(
        b"http://id.ndl.go.jp/auth/entity/00960195", b"http://example.org/x/1"
    )
    assert [a.id for a in authority.parse(xml)[0]] == ["00190555"]


def test_agent_without_reading_has_none():
    xml = (
        reply()
        .decode()
        .replace("<dcndl:transcription>ヤマダ, Jタ</dcndl:transcription>", "")
        .encode()
    )
    assert authority.parse(xml)[0][1] == Agent("00960195", "山田, J太", None)


def test_no_records_gives_empty_list():
    xml = (
        b'<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">'
        b"<numberOfRecords>0</numberOfRecords></searchRetrieveResponse>"
    )
    assert authority.parse(xml) == []


def test_strip_date():
    assert authority.strip_date("吉田, 桃子, 1982-") == ("吉田, 桃子", "1982-")
    assert authority.strip_date("吉田, 桃子, 1982-2020") == ("吉田, 桃子", "1982-2020")
    assert authority.strip_date("山田, J太") == ("山田, J太", None)

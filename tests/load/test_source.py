"""source: records sorted by id, text fields trimmed, and the base's table
list read failing closed (no network)."""

import copy
import json

import pytest

import config
import source
from tests.load.conftest import REPO

META_TABLES = REPO / "tests" / "load" / "fixtures" / "airtable_meta_tables.json"


class FakeTable:
    def __init__(self, api, table_id):
        self.api = api
        self.table_id = table_id

    def all(self, **kwargs):
        self.api.calls.append((self.table_id, kwargs.get("fields")))
        return self.api.records


class FakeApi:
    def __init__(self, records):
        self.records = records
        self.calls = []

    def table(self, base_id, table_id):
        return FakeTable(self, table_id)


def test_fetch_trims_text_fields():
    records = [
        {
            "id": "recB",
            "fields": {
                "名前": "双龍 ",
                "ヨミ": " ソウリュウ",
                "notes": "メモ\n",
                "空": "   ",
                "サークル": ["recA"],
            },
        },
        {"id": "recA", "fields": {"名前": "x"}},
    ]
    out = source.fetch(FakeApi(records), "app", ["著者"])
    assert [r["id"] for r in out["著者"]] == ["recA", "recB"]
    assert out["著者"][1]["fields"] == {
        "名前": "双龍",
        "ヨミ": "ソウリュウ",
        "notes": "メモ",
        "サークル": ["recA"],
    }


def _meta_reply():
    return json.loads(META_TABLES.read_text(encoding="utf-8"))


def test_tables_from_meta_reads_the_captured_reply():
    tables = source.tables_from_meta(_meta_reply())
    assert len(tables) == 14
    assert (
        source.BaseTable("tbl7eBgGJU99Zbsge", "電子単行本", "単行本のタイトル")
        in tables
    )
    assert source.BaseTable("tblq56fSC7TeefEdv", "掲載", "Name") in tables
    ids = {t.id for t in tables}
    assert set(config.AIRTABLE_TABLES.values()) <= ids


def _without_primary(reply):
    del reply["tables"][0]["primaryFieldId"]


def _primary_not_among_fields(reply):
    reply["tables"][0]["primaryFieldId"] = "fldNOTAFIELD00000"


def _with_offset(reply):
    reply["offset"] = "itrXXXXXXXXXXXXXX/tblXXXXXXXXXXXXXX"


@pytest.mark.parametrize(
    "break_it", [_without_primary, _primary_not_among_fields, _with_offset]
)
def test_tables_from_meta_fails_closed(break_it):
    reply = copy.deepcopy(_meta_reply())
    break_it(reply)
    with pytest.raises(source.MetaShapeError):
        source.tables_from_meta(reply)


def test_fetch_titles_asks_for_the_primary_field_only():
    records = [
        {"id": "recB", "fields": {"Name": " 連載B "}},
        {"id": "recA", "fields": {"Name": "連載A"}},
    ]
    api = FakeApi(records)
    table = source.BaseTable("tblq56fSC7TeefEdv", "掲載", "Name")
    out = source.fetch_titles(api, "app", [table])
    assert out == {
        "掲載": [
            {"id": "recA", "fields": {"Name": "連載A"}},
            {"id": "recB", "fields": {"Name": "連載B"}},
        ]
    }
    assert api.calls == [("tblq56fSC7TeefEdv", ["Name"])]

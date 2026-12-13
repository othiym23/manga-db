"""source.fetch: records sorted by id, text fields trimmed (no network)."""

import source


class FakeTable:
    def __init__(self, records):
        self.records = records

    def all(self):
        return self.records


class FakeApi:
    def __init__(self, records):
        self.records = records

    def table(self, base_id, table_id):
        return FakeTable(self.records)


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

import csv

from report import Kind, Report


def test_skips_fail_unless_allowed():
    r = Report()
    r.add(Kind.SKIPPED, "紙単行本", "rec00000000000001", detail="no レーベル")
    assert r.exit_status(allow_skips=False) == 1
    assert r.exit_status(allow_skips=True) == 0
    # an unaccounted record fails the run even with --allow-skips
    r.add(Kind.UNACCOUNTED, "紙単行本", "rec00000000000002")
    assert r.exit_status(allow_skips=True) == 1


def test_merged_and_unresolved_fail():
    for kind in (Kind.MERGED, Kind.FOLDED, Kind.UNRESOLVED):
        r = Report()
        r.add(kind, "出版社", "rec00000000000001")
        assert r.exit_status(allow_skips=False) == 1


def test_informational_kinds_do_not_fail():
    r = Report()
    r.add(Kind.KEPT_EDITED, "出版社", "rec00000000000001")
    r.add(Kind.UNKNOWN_FIELD, "出版社", "", target="founded")
    r.add(Kind.LINK_REMOVED, "出版社", "rec00000000000001")
    assert r.exit_status(allow_skips=False) == 0


def test_merge_takes_items_and_loaded():
    a, b = Report(), Report()
    a.mark_loaded("出版社", "rec1")
    b.add(Kind.SKIPPED, "出版社", "rec3")
    b.mark_loaded("出版社", "rec2")
    a.merge(b)
    assert a.loaded == {("出版社", "rec1"), ("出版社", "rec2")}
    assert a.items == b.items


def test_counts():
    r = Report()
    r.add(Kind.GONE, "出版社", "rec1")
    r.add(Kind.GONE, "出版社", "rec2")
    assert r.counts() == {Kind.GONE: 2}


def test_csv_lists_every_item(tmp_path):
    r = Report()
    r.add(Kind.SKIPPED, "紙単行本", "rec1", detail="no レーベル, really")
    r.add(Kind.ISBN_REVIEW, "書籍", "rec2", target="巻 3", candidates="a|b")
    path = r.write_csv(tmp_path / "data" / "review")
    assert path.name.startswith("load-") and path.suffix == ".csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    assert lines[0] == "kind,source_table,source_record,target,detail,candidates,title"
    rows = list(csv.reader(lines))
    assert rows[1][0] == "skipped" and rows[1][4] == "no レーベル, really"
    assert rows[2][5] == "a|b"


def test_csv_title_is_the_source_records(tmp_path):
    r = Report()
    r.add(Kind.SKIPPED, "紙単行本", "rec1")
    r.add(Kind.GONE, "紙単行本", "rec2")  # no longer in Airtable: no title
    r.add(Kind.ISBN_REVIEW, "", "")  # no source record
    path = r.write_csv(tmp_path, titles={("紙単行本", "rec1"): "宝石の国１３"})
    rows = list(csv.reader(path.read_text(encoding="utf-8").splitlines()))
    assert [row[6] for row in rows[1:]] == ["宝石の国１３", "", ""]
    assert all(len(row) == 7 for row in rows)


def test_write_csv_prefix(tmp_path):
    r = Report()
    r.add(Kind.DISCOVERED, "", "")
    path = r.write_csv(tmp_path, prefix="discover")
    assert path.name.startswith("discover-") and path.suffix == ".csv"


def test_discovery_kinds_not_failing():
    r = Report()
    for kind in (
        Kind.DISCOVERED,
        Kind.DISCOVERY_REVIEW,
        Kind.KNOWN_AWAITING_ISBN,
        Kind.REQUEST_FAILED,
        Kind.HARVEST_WINDOW,
        Kind.HARVEST_SKIPPED,
        Kind.SUMMARY,
        Kind.ADOPTED_DISCOVERED,
        Kind.SOURCE_CHECKED,
        Kind.ISBN_SET,
        Kind.RELATION_KEPT,
    ):
        r.add(kind, "", "")
    assert r.exit_status(allow_skips=False) == 0

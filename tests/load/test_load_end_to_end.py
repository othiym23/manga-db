"""The whole `load` command against a migrated database, with a fake source.

source.fetch is replaced by records built with conftest.rec: nothing calls
Airtable. Credentials are sentinels; the review CSV lands in tmp_path.
"""

import csv
import importlib.util

import dotenv
import psycopg
import pytest

import source
from tests.load.conftest import REPO, rec

pytestmark = pytest.mark.docker

JP_PUB = rec("PJ", 会社名="講談社", Country="日本")
US_PUB = rec("PU", 会社名="VIZ Media", Country="USA")
SHOP = rec("S1", name="とらのあな")
JP_LABEL = rec("LJ", **{"spine text": "アフタヌーンKC", "出版社": [JP_PUB["id"]]})
US_LABEL = rec(
    "LU",
    **{
        "imprint name": "Viz Signature",
        "spine text": "VIZ SIGNATURE",
        "出版社": [US_PUB["id"]],
    },
)
HERO = rec(
    "LH",
    **{
        "imprint name": "Hero Bunko",
        "spine text": "HERO BUNKO",
        "出版社": [JP_PUB["id"]],
    },
)
YAMADA = rec("A1", **{"名前": "山田太郎", "ヨミ": "ヤマダタロウ", "romaji name": "Y"})
SATO = rec("A2", **{"名前": "佐藤花子", "ヨミ": "サトウハナコ", "romaji name": "S"})
AMAZON = "https://www.amazon.co.jp/dp/4088820797"


def manga(suffix, work_record, number, title, label=JP_LABEL, **fields):
    values = {
        "単行本のタイトル": title,
        "作品": [work_record["id"]],
        "巻次": number,
        "著者": [YAMADA["id"]],
        "レーベル": [label["id"]],
        "status": "shelved",
        "read?": "日本語",
    }
    return rec(suffix, **(values | fields))


def sample():
    """Twenty records across every table."""
    hoseki = rec("W1", 原題="宝石の国", 日本版既刊=13)
    mezon = rec(
        "W2", 原題="めぞん一刻", **{"licensed?": True, "licensed title": "Maison"}
    )
    shinsou = rec("W3", 原題="宝石の国（新装版）")
    novel = rec("W4", 原題="小説だけ")
    vols = [
        manga("V1", hoseki, 1, "宝石の国１", **{"Amazon page": AMAZON}),
        manga("V2", hoseki, 13, "宝石の国１３"),
        manga("V3", hoseki, 13, "宝石の国１３（特装版）"),
        manga("V4", hoseki, 13, "宝石の国１３", status="duplicate"),
        manga("V5", mezon, 1, "めぞん一刻（ワイド版）①"),
        manga("V6", mezon, 5, "Maison Ikkoku, Vol. 5", label=US_LABEL),
        manga(
            "V7",
            shinsou,
            1,
            "宝石の国 新装版 1",
            **{
                "Amazon page": AMAZON,
                "publisher page": "https://example.jp/9784088854083",
            },
        ),
    ]
    books = [
        rec(
            "B1",
            **{
                "単行本のタイトル": "小説だけ",
                "作品": [novel["id"]],
                "インプリント": [HERO["id"]],
                "作家": [SATO["id"]],
                "挿絵画家": [YAMADA["id"]],
                "status": "want",
                "publish date": "2020-01-10",
            },
        )
    ]
    all_records = {
        "出版社": [JP_PUB, US_PUB],
        "stores": [SHOP],
        "レーベル": [JP_LABEL, US_LABEL, HERO],
        "著者": [YAMADA, SATO],
        "サークル": [],
        "作品": [hoseki, mezon, shinsou, novel],
        "紙単行本": vols,
        "書籍": books,
        "同人誌": [],
        "雑誌": [],
        "号": [],
        "購入": [],
    }
    assert sum(len(v) for v in all_records.values()) == 20
    return all_records


@pytest.fixture
def cli(tmp_path, monkeypatch, migrated_db):
    """main(), with sentinel credentials, LOAD_DSN set and cwd in tmp_path."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("AIRTABLE_PAT", "patSENTINEL")
    monkeypatch.setenv("BASE_ID", "appSENTINEL")
    monkeypatch.setenv("LOAD_DSN", migrated_db)
    spec = importlib.util.spec_from_file_location(
        "load_cli_e2e", REPO / "scripts" / "load" / "__main__.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def use(monkeypatch, all_records):
    def fake_fetch(api, base_id, tables):
        return {t: list(all_records[t]) for t in tables}

    monkeypatch.setattr(source, "fetch", fake_fetch)


def report_rows(tmp_path):
    """The rows of the newest review CSV."""
    path = max((tmp_path / "data" / "review").glob("load-*.csv"))
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def rows(dsn, query):
    with psycopg.connect(dsn) as conn:
        return conn.execute(query).fetchall()


COUNTS = """
SELECT (SELECT count(*) FROM "出版社"), (SELECT count(*) FROM "小売店"),
       (SELECT count(*) FROM "シリーズ"), (SELECT count(*) FROM "個人"),
       (SELECT count(*) FROM "著作"), (SELECT count(*) FROM "表現形"),
       (SELECT count(*) FROM edition_run), (SELECT count(*) FROM "巻"),
       (SELECT count(*) FROM "体現形"), (SELECT count(*) FROM "体現形_シリーズ"),
       (SELECT count(*) FROM "個別資料"), (SELECT count(*) FROM "関連")
"""


def test_end_to_end_rerun_is_noop(cli, monkeypatch, tmp_path, migrated_db):
    # A re-run with no changes is a no-op (the whole load)
    use(monkeypatch, sample())
    assert cli.main(["load", "--no-images"]) == 0
    first = report_rows(tmp_path)
    assert rows(migrated_db, COUNTS) == [(2, 1, 3, 2, 3, 4, 6, 6, 7, 7, 8, 4)]
    conflicts = [r for r in first if r["kind"] == "isbn-conflict"]
    assert [r["source_record"] for r in conflicts] == [rec("V7")["id"]]
    before = rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2")
    sources = rows(migrated_db, "SELECT * FROM ingest.load_source ORDER BY 1, 2, 3, 4")
    counts = rows(migrated_db, COUNTS)
    modified = rows(
        migrated_db,
        'SELECT max(modified_at) FROM "体現形" UNION ALL '
        'SELECT max(modified_at) FROM "個別資料"',
    )

    assert cli.main(["load", "--no-images"]) == 0
    second = report_rows(tmp_path)
    assert sorted(r["kind"] for r in second) == sorted(r["kind"] for r in first)
    assert rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2") == before
    assert (
        rows(migrated_db, "SELECT * FROM ingest.load_source ORDER BY 1, 2, 3, 4")
        == sources
    )
    assert rows(migrated_db, COUNTS) == counts
    assert (
        rows(
            migrated_db,
            'SELECT max(modified_at) FROM "体現形" UNION ALL '
            'SELECT max(modified_at) FROM "個別資料"',
        )
        == modified
    )


def test_merge_fails_run(cli, monkeypatch, tmp_path, migrated_db):
    # Same 巻次, different titles is a merge
    all_records = sample()
    shinya = rec("W9", 原題="深夜食堂")
    a = manga("M1", shinya, 24, "深夜食堂２４")
    b = manga("M2", shinya, 24, "深夜食堂２５")
    all_records["作品"].append(shinya)
    all_records["紙単行本"] += [a, b]
    use(monkeypatch, all_records)
    assert cli.main(["load", "--no-images"]) == 1
    merged = [r for r in report_rows(tmp_path) if r["kind"] == "merged"]
    assert sorted(r["source_record"] for r in merged) == [a["id"], b["id"]]
    assert rows(
        migrated_db,
        'SELECT count(*) FROM "巻" k JOIN "表現形" e ON e.id = k."表現形_id" '
        'JOIN "著作" w ON w.id = e."著作_id" WHERE w.title = \'深夜食堂\'',
    ) == [(0,)]
    # the rest of the run still loaded
    assert rows(migrated_db, 'SELECT count(*) FROM "個別資料"') == [(8,)]


def test_volume_zero_fails_the_run(cli, monkeypatch, tmp_path, migrated_db):
    all_records = sample()
    zero = manga("V0", all_records["作品"][0], 0, "宝石の国０")
    all_records["紙単行本"].append(zero)
    use(monkeypatch, all_records)
    assert cli.main(["load", "--no-images"]) == 1
    skipped = [r for r in report_rows(tmp_path) if r["kind"] == "skipped"]
    assert [r["source_record"] for r in skipped] == [zero["id"]]
    # nothing of it loaded: the counts are the sample's
    assert rows(migrated_db, COUNTS) == [(2, 1, 3, 2, 3, 4, 6, 6, 7, 7, 8, 4)]
    assert cli.main(["load", "--no-images", "--allow-skips"]) == 0


def test_only_book_table_runs_the_volume_step_once(
    cli, monkeypatch, tmp_path, migrated_db
):
    use(monkeypatch, sample())
    assert cli.main(["load", "--no-images"]) == 0
    assert cli.main(["load", "--no-images", "--only", "紙単行本", "書籍"]) == 0
    kinds = [r["kind"] for r in report_rows(tmp_path)]
    assert kinds.count("isbn-conflict") == 1
    assert kinds.count("unknown-credit") == 2


# A 個人 or サークル deleted in Postgres (KEPT_DELETED) must not resolve: a new
# link to it is UNRESOLVED, not a ForeignKeyViolation that rolls the step back
# and, for サークル, stops the run before 作品 and the volume steps.

SUZUKI = rec("A3", **{"名前": "鈴木一郎", "ヨミ": "スズキイチロウ", "romaji name": "S"})


def later_steps_ran(capsys):
    out, err = capsys.readouterr()
    assert "failed" not in err
    assert "作品: 4 records read" in out
    assert "紙単行本: 7 records read" in out


def unresolved(tmp_path, target):
    return [
        r["source_record"]
        for r in report_rows(tmp_path)
        if r["kind"] == "unresolved" and r["target"] == target
    ]


def delete_rows(dsn, *statements):
    with psycopg.connect(dsn) as conn:
        for statement in statements:
            conn.execute(statement)
        conn.commit()


def test_alias_to_person_deleted_in_postgres_is_unresolved(
    cli, monkeypatch, tmp_path, migrated_db, capsys
):
    all_records = sample()
    all_records["著者"].append(SUZUKI)
    use(monkeypatch, all_records)
    assert cli.main(["load", "--no-images"]) == 0
    delete_rows(migrated_db, 'DELETE FROM "個人" WHERE "優先名称" = \'鈴木一郎\'')
    capsys.readouterr()
    yamada = rec("A1", **YAMADA["fields"] | {"別名": [SUZUKI["id"]]})
    all_records["著者"] = [yamada, SATO, SUZUKI]
    assert cli.main(["load", "--no-images"]) == 1
    later_steps_ran(capsys)
    assert unresolved(tmp_path, "個人と個人との関連") == [YAMADA["id"]]
    assert rows(migrated_db, 'SELECT count(*) FROM "個人と個人との関連"') == [(0,)]


def test_membership_of_person_deleted_in_postgres_is_unresolved(
    cli, monkeypatch, tmp_path, migrated_db, capsys
):
    all_records = sample()
    all_records["著者"].append(SUZUKI)
    circle = rec("C1", Name="アトリエ", ヨミ="アトリエ", 著者=[YAMADA["id"]])
    all_records["サークル"] = [circle]
    use(monkeypatch, all_records)
    assert cli.main(["load", "--no-images"]) == 0
    delete_rows(migrated_db, 'DELETE FROM "個人" WHERE "優先名称" = \'鈴木一郎\'')
    capsys.readouterr()
    circle["fields"]["著者"] = [YAMADA["id"], SUZUKI["id"]]
    assert cli.main(["load", "--no-images"]) == 1
    later_steps_ran(capsys)
    assert unresolved(tmp_path, "個人_サークル") == [circle["id"]]
    assert rows(migrated_db, 'SELECT count(*) FROM "個人_サークル"') == [(1,)]


def test_membership_of_circle_deleted_in_postgres_is_unresolved(
    cli, monkeypatch, tmp_path, migrated_db, capsys
):
    all_records = sample()
    all_records["著者"].append(SUZUKI)
    circle = rec("C1", Name="アトリエ", ヨミ="アトリエ", 著者=[SUZUKI["id"]])
    all_records["サークル"] = [circle]
    use(monkeypatch, all_records)
    assert cli.main(["load", "--no-images"]) == 0
    delete_rows(
        migrated_db,
        'DELETE FROM "個人_サークル"',
        'DELETE FROM "サークル" WHERE id NOT IN (SELECT "サークル_id" FROM stand_in_circle)',
    )
    capsys.readouterr()
    circle["fields"]["著者"] = [YAMADA["id"], SUZUKI["id"]]
    assert cli.main(["load", "--no-images"]) == 1
    later_steps_ran(capsys)
    assert unresolved(tmp_path, "個人_サークル") == [circle["id"], circle["id"]]
    assert rows(migrated_db, 'SELECT count(*) FROM "サークル"') == [
        (2,)
    ]  # the stand-ins
    assert rows(migrated_db, 'SELECT count(*) FROM "個人_サークル"') == [(0,)]


def test_relation_loads_in_the_full_run(cli, monkeypatch, tmp_path, migrated_db):
    all_records = sample()
    hoseki = all_records["作品"][0]
    spin = rec(
        "W8",
        原題="宝石の国外伝",
        関連作品=[hoseki["id"]],
        関連の種類="スピンオフ",
    )
    all_records["作品"].append(spin)
    use(monkeypatch, all_records)
    assert cli.main(["load", "--no-images"]) == 0
    assert rows(
        migrated_db,
        'SELECT a.title, b.title, r."関連指示子" FROM "著作間の関連" r '
        'JOIN "著作" a ON a.id = r."記述対象_著作_id" '
        'JOIN "著作" b ON b.id = r."関連先_著作_id"',
    ) == [("宝石の国", "宝石の国外伝", "スピンオフ")]


def test_link_without_category_fails_the_run(cli, monkeypatch, tmp_path, migrated_db):
    all_records = sample()
    hoseki = all_records["作品"][0]
    all_records["作品"].append(rec("W8", 原題="宝石の国外伝", 関連作品=[hoseki["id"]]))
    use(monkeypatch, all_records)
    assert cli.main(["load", "--no-images"]) == 1
    assert rows(migrated_db, 'SELECT count(*) FROM "著作間の関連"') == [(0,)]
    assert cli.main(["load", "--no-images", "--allow-skips"]) == 0

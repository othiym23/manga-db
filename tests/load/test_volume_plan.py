"""Volume planning (pure): 紙単行本 and 書籍 -> Volumes -> Editions, credits."""

import pytest

import volumes
import works
from tests.load.conftest import rec
from report import Kind, Report
from volumes import Lookups, format_巻次, volume_edition

JP_PUB = rec("PJ", 会社名="講談社", Country="日本")
US_PUB = rec("PU", 会社名="VIZ Media", Country="USA")
FR_PUB = rec("PF", 会社名="Kana", Country="France")
JP_LABEL = rec("LJ", **{"spine text": "アフタヌーンKC", "出版社": [JP_PUB["id"]]})
US_LABEL = rec("LU", **{"imprint name": "Viz Signature", "出版社": [US_PUB["id"]]})
FR_LABEL = rec("LF", **{"imprint name": "Kana Big", "出版社": [FR_PUB["id"]]})
HERO = rec("LH", **{"imprint name": "Hero Bunko", "出版社": [JP_PUB["id"]]})
KAWADE = rec("LK", **{"imprint name": "Kawade Shobō Shinsha", "出版社": [JP_PUB["id"]]})
PUBLISHERS = [JP_PUB, US_PUB, FR_PUB]
LABELS = [JP_LABEL, US_LABEL, FR_LABEL, HERO, KAWADE]

YAMADA = "rec" + "A1".rjust(14, "0")
SATO = "rec" + "A2".rjust(14, "0")
SUZUKI = "rec" + "A3".rjust(14, "0")
CREATORS = {YAMADA: "山田太郎", SATO: "佐藤花子", SUZUKI: "鈴木一郎"}


def work(suffix, title, **fields):
    return rec(suffix, **({"原題": title} | fields))


def manga(suffix, work_record, number, title="", label=JP_LABEL, **fields):
    values = {
        "単行本のタイトル": title,
        "作品": [work_record["id"]],
        "巻次": number,
        "著者": [YAMADA],
        "status": "shelved",
        "read?": "日本語",
    }
    if label is not None:
        values["レーベル"] = [label["id"]]
    return rec(suffix, **(values | fields))


def book(suffix, work_record, title, number=None, label=HERO, **fields):
    values = {
        "単行本のタイトル": title,
        "作品": [work_record["id"]],
        "インプリント": [label["id"]],
        "作家": [SATO],
        "status": "shelved",
    }
    if number is not None:
        values["巻数"] = number
    return rec(suffix, **(values | fields))


def run(work_records, manga_records=(), book_records=()):
    """Plan works (for the real work_key), then volumes. Returns
    (VolumePlan, volume Report, resolved Volumes by record id)."""
    all_records = {
        "出版社": PUBLISHERS,
        "レーベル": LABELS,
        "作品": list(work_records),
        "紙単行本": list(manga_records),
        "書籍": list(book_records),
    }
    wp = works.plan(
        all_records["作品"],
        works.volumes_by_work(all_records["紙単行本"], all_records["書籍"]),
        CREATORS,
        works.label_info(LABELS, PUBLISHERS),
        Report(),
    )
    ctx = Lookups.build(all_records, wp.work_key, frozenset(wp.anthologies))
    report = Report()
    p = volumes.plan(all_records, ctx, report)
    return p, report, {v.record_id: v for e in p.editions for v in e.volumes}


def kinds(report, kind):
    return [item for item in report.items if item.kind == kind]


def edition_of(p, record_id):
    return next(e for e in p.editions if record_id in {v.record_id for v in e.volumes})


# --- pure helpers ------------------------------------------------------------


def test_format_kanji():
    assert [format_巻次(x) for x in (3.0, 8.5, None)] == ["3", "8.5", "1"]
    assert format_巻次(12) == "12"


def test_format_kanji_decimal_without_float_noise():
    # 書籍 巻数 is a decimal field (安達としまむら's omake): never "1.5000001"
    # or "1.0".
    assert [format_巻次(x) for x in (1.5, 1.5000001, 2.0, 0.9999999)] == [
        "1.5",
        "1.5",
        "2",
        "1",
    ]
    assert format_巻次(25.25) == "25.25"


def test_volume_not_whole_from_one_is_skipped():
    # Owner decision (#200): an Airtable book's 巻次 / 巻数 is a whole number
    # from 1; 0 and decimals are SKIPPED with the value, a whole number loads
    def detail(field, value):
        return (
            f"{field} {value} is not a whole number from 1: "
            "give the book its own 作品 (#200)"
        )

    w, novels = work("W1", "X"), work("W2", "安達としまむら")
    zero, half, whole = (
        manga("M1", w, 0, "X 0"),
        manga("M2", w, 8.5, "X 8.5"),
        manga("M3", w, 8.0, "X 8"),
    )
    b_zero, b_half = (
        book("B1", novels, "安達としまむら 0", 0.0),
        book("B2", novels, "安達としまむら SS", 1.5),
    )
    p, report, by_id = run([w, novels], [zero, half, whole], [b_zero, b_half])
    assert [v.record_id for e in p.editions for v in e.volumes] == [whole["id"]]
    assert by_id[whole["id"]].巻次 == "8"
    assert sorted((i.source_record, i.detail) for i in kinds(report, Kind.SKIPPED)) == [
        (b_zero["id"], detail("巻数", "0")),
        (b_half["id"], detail("巻数", "1.5")),
        (zero["id"], detail("巻次", "0")),
        (half["id"], detail("巻次", "8.5")),
    ]
    assert {i.kind for i in report.items} <= {Kind.SKIPPED, Kind.UNKNOWN_CREDIT}
    # the 巻次 check comes before the 作品 check: unplanned 作品 is still SKIPPED
    ctx = Lookups.build(
        {
            "出版社": PUBLISHERS,
            "レーベル": LABELS,
            "作品": [w],
            "紙単行本": [zero],
            "書籍": [],
        },
        {},
    )
    r = Report()
    assert volumes.resolve(zero, "紙単行本", ctx, r) is None
    assert [i.kind for i in r.items] == [Kind.SKIPPED]


def test_volume_edition_rules():
    assert volume_edition("宝石の国１３", "宝石の国", "ja", None, "紙単行本") == (
        "単行本",
        "通常版",
    )
    assert volume_edition("X 1", "X（新装版）", "ja", None, "紙単行本") == (
        "新装版",
        "通常版",
    )
    assert volume_edition("小説 X", "X", "ja", "Hero Bunko", "書籍") == (
        "文庫版",
        "通常版",
    )


# --- spec scenarios ------------------------------------------------------------


def test_japanese_volume_resolves():
    w = work("W1", "宝石の国")
    m = manga("M1", w, 3, "宝石の国３", **{"Amazon page": "https://x/dp/4063881695"})
    p, report, by_id = run([w], [m])
    v = by_id[m["id"]]
    assert v.source_table == "紙単行本"
    assert v.work_id == w["id"]
    assert v.title == "宝石の国３"
    assert v.language == "ja"
    assert v.edition_type == "単行本"
    assert v.巻次 == "3"
    assert v.版表示 == "通常版"
    assert v.label_id == JP_LABEL["id"]
    assert v.publisher_id == JP_PUB["id"]
    assert v.isbn == "9784063881691"
    assert v.status == "shelved"
    assert v.read_status == "read in Japanese"
    assert v.creators == ((YAMADA, "unknown"),)
    assert len(p.editions) == 1
    assert not [i for i in report.items if i.kind != Kind.UNKNOWN_CREDIT]


def test_english_volume_language():
    w = work("W1", "ベルセルク", **{"licensed?": True})
    m = manga("M1", w, 1, "Berserk 1", label=US_LABEL)
    _, report, by_id = run([w], [m])
    assert by_id[m["id"]].language == "en"
    assert by_id[m["id"]].publisher_id == US_PUB["id"]


def test_duplicate_with_twin_is_copy_two():
    w = work("W1", "X")
    first = manga("M2", w, 2, "X２")
    second = manga("M1", w, 2, "X２", status="duplicate")
    p, report, by_id = run([w], [second, first])
    edition = edition_of(p, first["id"])
    assert [v.record_id for v in edition.volumes] == [first["id"], second["id"]]
    assert by_id[second["id"]].status == "duplicate"
    pairing = kinds(report, Kind.COPY_PAIRING)
    assert [i.source_record for i in pairing] == [second["id"]]
    assert pairing[0].candidates == first["id"]
    assert not kinds(report, Kind.SUPERSEDED)


def test_duplicate_without_twin_is_superseded():
    w = work("W1", "X")
    old = manga("M1", w, 5, "X 5", label=US_LABEL, status="duplicate")
    new = manga("M2", w, 6, "X 6", label=US_LABEL)
    p, report, by_id = run([w], [old, new])
    assert by_id[old["id"]].status == "superseded"
    assert len(edition_of(p, old["id"]).volumes) == 1
    assert [i.source_record for i in kinds(report, Kind.SUPERSEDED)] == [old["id"]]


def test_novelization_is_own_work():
    w = work("W1", "とんがり帽子のアトリエ")
    m1, m2 = manga("M1", w, 1, "とんがり帽子のアトリエ１"), manga("M2", w, 2, "")
    b1 = book("B1", w, "小説 X １", 1)
    b2 = book("B2", w, "小説 X ２", 2)
    p, report, by_id = run([w], [m1, m2], [b1, b2])
    key = f"novel:{w['id']}:小説 X"
    assert by_id[b1["id"]].work_id == key
    assert by_id[b2["id"]].work_id == key
    assert [by_id[b["id"]].巻次 for b in (b1, b2)] == ["1", "2"]
    manga_works = {by_id[m["id"]].work_id for m in (m1, m2)}
    assert manga_works == {w["id"]}
    assert not kinds(report, Kind.UNRESOLVED)


def test_novelization_title_drops_fullwidth_number():
    w = work("W1", "X")
    m = manga("M1", w, 1, "X１")
    b1 = book("B1", w, "小説 X １２", 12)
    b2 = book("B2", w, "小説 X ②", 2)
    _, report, by_id = run([w], [m], [b1, b2])
    assert by_id[b1["id"]].work_id == f"novel:{w['id']}:小説 X"
    assert by_id[b2["id"]].work_id == f"novel:{w['id']}:小説 X"


def test_same_isbn_two_copies():
    w = work("W1", "X")
    url = "https://www.amazon.co.jp/dp/4063881695"
    a = manga("M1", w, 3, "X ３", **{"Amazon page": url})
    b = manga("M2", w, 3, "X 3 (帯付き)", **{"Amazon page": url})
    p, report, _ = run([w], [a, b])
    assert len(p.editions) == 1
    assert [v.record_id for v in p.editions[0].volumes] == [a["id"], b["id"]]
    assert [i.source_record for i in kinds(report, Kind.COPY_PAIRING)] == [b["id"]]
    assert not kinds(report, Kind.MERGED)


def test_bundle_same_isbn_is_copy():
    w = work("W1", "気になってる人が男じゃなかった")
    url = "https://www.kadokawa.co.jp/product/9784046077240/"
    a = manga("M1", w, 4, "気になってる人が男じゃなかった４", **{"publisher page": url})
    b = manga(
        "M2",
        w,
        4,
        "気になってる人が男じゃなかった４ w/canvas tote bag",
        **{"publisher page": url},
    )
    p, report, by_id = run([w], [a, b])
    assert by_id[a["id"]].isbn == "9784046077240"
    assert len(p.editions) == 1 and len(p.editions[0].volumes) == 2
    assert not kinds(report, Kind.MERGED)


def test_same_kanji_different_titles_is_merge():
    w = work("W1", "深夜食堂")
    a = manga("M1", w, 24, "深夜食堂２４")
    b = manga("M2", w, 24, "深夜食堂２５")
    p, report, by_id = run([w], [a, b])
    assert p.editions == []
    merged = kinds(report, Kind.MERGED)
    assert sorted(i.source_record for i in merged) == [a["id"], b["id"]]
    assert merged[0].candidates == b["id"]
    assert merged[0].detail == (
        f"same 著作, language, edition type, 巻次, 出版社 and 版表示 as {b['id']} "
        "with a different title; none of them loads"
    )
    assert report.exit_status(allow_skips=False) == 1


ISBN_A, ISBN_B = "9784063881691", "9784046077240"


def page(isbn):
    return {"publisher page": f"https://example.jp/product/{isbn}/"}


def test_different_isbns_different_titles_is_merge():
    w = work("W1", "凪のお暇")
    a = manga("M1", w, 11, "凪のお暇１１", **page(ISBN_A))
    b = manga("M2", w, 11, "凪のお暇１２", **page(ISBN_B))
    p, report, _ = run([w], [a, b])
    assert p.editions == []
    assert sorted(i.source_record for i in kinds(report, Kind.MERGED)) == [
        a["id"],
        b["id"],
    ]
    assert not kinds(report, Kind.ISBN_REVIEW)


def test_same_title_different_isbns_split_for_review():
    w = work("W1", "陰キャギャルでもイキがりたい！")
    a = manga("M1", w, 3, "陰キャギャルでもイキがりたい！３", **page(ISBN_A))
    b = manga("M2", w, 3, "陰キャギャルでもイキがりたい！３", **page(ISBN_B))
    c = manga("M3", w, 3, "陰キャギャルでもイキがりたい！３", **page(ISBN_A))
    p, report, _ = run([w], [a, b, c])
    assert sorted([v.record_id for v in e.volumes] for e in p.editions) == [
        [a["id"], c["id"]],
        [b["id"]],
    ]
    review = kinds(report, Kind.ISBN_REVIEW)
    assert review and all(
        "same title, different ISBNs" in i.detail and ISBN_A in i.detail for i in review
    )
    assert not kinds(report, Kind.MERGED)
    assert report.exit_status(allow_skips=False) == 0


def test_isbnless_record_in_multi_isbn_cluster_is_merged():
    w = work("W1", "X")
    a = manga("M1", w, 7, "X７", **page(ISBN_A))
    b = manga("M2", w, 7, "X７", **page(ISBN_B))
    c = manga("M3", w, 7, "X７")
    p, report, _ = run([w], [a, b, c])
    assert len(p.editions) == 2
    [item] = kinds(report, Kind.MERGED)
    assert item.source_record == c["id"]
    assert "ambiguous: several ISBNs share this title" in item.detail


@pytest.mark.parametrize(
    ("regular", "special", "marker"),
    [
        ("女の園の星５", "女の園の星５特装版", "特装版"),
        ("雨宮さん3巻", "雨宮さん3巻　特別版", "特別版"),
    ],
)
def test_unparenthesized_special_edition(regular, special, marker):
    w = work("W1", "X")
    a = manga("M1", w, 5, regular, **page(ISBN_A))
    b = manga("M2", w, 5, special, **page(ISBN_B))
    p, report, by_id = run([w], [a, b])
    assert by_id[a["id"]].版表示 == "通常版"
    assert by_id[b["id"]].版表示 == marker
    assert len(p.editions) == 2
    assert not kinds(report, Kind.MERGED)


def test_no_label_is_skipped():
    w = work("W1", "X")
    m = manga("M1", w, 1, "X１", label=None)
    p, report, _ = run([w], [m])
    assert p.editions == []
    [item] = kinds(report, Kind.SKIPPED)
    assert (item.source_table, item.source_record) == ("紙単行本", m["id"])
    assert "no レーベル" in item.detail


def test_volume_on_french_publisher_is_skipped():
    w = work("W1", "X")
    m = manga("M1", w, 1, "X 1", label=FR_LABEL)
    p, report, _ = run([w], [m])
    assert p.editions == []
    [item] = kinds(report, Kind.SKIPPED)
    assert item.source_record == m["id"]
    assert item.detail == "no language for country fr"


def test_edition_marker_in_volume_title():
    w = work("W1", "めぞん一刻")
    m = manga("M1", w, 1, "めぞん一刻（ワイド版）①")
    _, _, by_id = run([w], [m])
    v = by_id[m["id"]]
    assert (v.edition_type, v.版表示, v.巻次) == ("ワイド版", "通常版", "1")


def test_edition_marker_with_circled_number():
    assert volume_edition(
        "めぞん一刻（ワイド版）⑩", "めぞん一刻", "ja", None, "紙単行本"
    ) == (
        "ワイド版",
        "通常版",
    )
    assert volume_edition(
        "めぞん一刻(ワイド版) １０", "めぞん一刻", "ja", None, "紙単行本"
    ) == (
        "ワイド版",
        "通常版",
    )


def test_edition_from_work_title():
    w = work("W1", "レッド：1969~1972（新装版）")
    m = manga("M1", w, 1, "レッド １")
    _, _, by_id = run([w], [m])
    assert by_id[m["id"]].edition_type == "新装版"


def test_tokusoban_is_separate_edition():
    w = work("W1", "宝石の国")
    a = manga("M1", w, 13, "宝石の国１３")
    b = manga("M2", w, 13, "宝石の国１３（特装版）")
    p, report, by_id = run([w], [a, b])
    assert by_id[a["id"]].版表示 == "通常版"
    assert by_id[b["id"]].版表示 == "特装版"
    assert by_id[a["id"]].edition_type == by_id[b["id"]].edition_type == "単行本"
    assert len(p.editions) == 2
    assert not kinds(report, Kind.MERGED)


def test_listed_english_edition():
    w = work("W1", "めぞん一刻", **{"licensed?": True})
    ce = manga("M1", w, 5, "Maison Ikkoku Collector’s Edition, Vol. 5", label=US_LABEL)
    old = manga("M2", w, 5, "Maison Ikkoku: Empty Nest", label=US_LABEL)
    p, report, by_id = run([w], [ce, old])
    assert by_id[ce["id"]].edition_type == "ワイド版"
    assert by_id[old["id"]].edition_type == "単行本"
    assert edition_of(p, ce["id"]) is not edition_of(p, old["id"])
    assert not kinds(report, Kind.ENGLISH_EDITION_UNKNOWN)
    assert not kinds(report, Kind.MERGED)


def test_studio_proteus_tpb_is_its_own_english_edition():
    # Owner ruling (provisional, 2026-12-07): the Studio Proteus TPB is the
    # oversized Dark Horse trade paperback, a ワイド版; it no longer MERGEs with
    # the plain English volume 1.
    w = work("W1", "攻殻機動隊", **{"licensed?": True})
    plain = manga("M1", w, 1, "Ghost in the Shell", label=US_LABEL)
    tpb = manga("M2", w, 1, "Ghost in the Shell [Studio Proteus TPB]", label=US_LABEL)
    p, report, by_id = run([w], [plain, tpb])
    assert by_id[tpb["id"]].edition_type == "ワイド版"
    assert by_id[plain["id"]].edition_type == "単行本"
    assert edition_of(p, tpb["id"]) is not edition_of(p, plain["id"])
    assert not kinds(report, Kind.MERGED)


def test_collectors_title_is_not_an_edition():
    w = work("W1", "Collectors")
    m = manga("M1", w, 1, "Collectors①")
    _, report, by_id = run([w], [m])
    assert by_id[m["id"]].edition_type == "単行本"
    assert by_id[m["id"]].巻次 == "1"
    assert not kinds(report, Kind.ENGLISH_EDITION_UNKNOWN)


def test_unlisted_english_edition_reported():
    w = work("W1", "鋼の錬金術師", **{"licensed?": True})
    m = manga(
        "M1", w, 1, "Fullmetal Alchemist (Fullmetal Edition), Vol. 1", label=US_LABEL
    )
    _, report, by_id = run([w], [m])
    assert by_id[m["id"]].edition_type == "単行本"
    [item] = kinds(report, Kind.ENGLISH_EDITION_UNKNOWN)
    assert item.source_record == m["id"]
    assert report.exit_status(allow_skips=False) == 0


def test_no_edition_statement_is_tsujoban():
    w = work("W1", "X")
    m = manga("M1", w, 1, "X 1")
    _, _, by_id = run([w], [m])
    assert by_id[m["id"]].版表示 == "通常版"


def test_ln_creators_have_roles():
    w = work("W1", "小説")
    b = book("B1", w, "小説", 1, 挿絵画家=[SUZUKI])
    p, report, by_id = run([w], [], [b])
    assert by_id[b["id"]].creators == ((SATO, "著者"), (SUZUKI, "挿絵者"))
    assert {(c.creator, c.role, c.edition) for c in p.credits} == {
        (SATO, "著者", None),
        (SUZUKI, "挿絵者", ("書籍", b["id"])),
    }
    assert not kinds(report, Kind.UNKNOWN_CREDIT)


def test_series_credit_stays_on_work():
    w = work("W1", "X")
    a, b = manga("M1", w, 1, "X 1"), manga("M2", w, 2, "X 2")
    p, report, _ = run([w], [a, b])
    assert [(c.work, c.creator, c.role, c.edition, c.sources) for c in p.credits] == [
        (
            w["id"],
            YAMADA,
            "unknown",
            None,
            (("紙単行本", a["id"]), ("紙単行本", b["id"])),
        )
    ]
    [item] = kinds(report, Kind.UNKNOWN_CREDIT)
    assert item.source_record == a["id"]


def test_anthology_credits_are_per_edition():
    w = work("W1", "アンソロジー", アンソロジー=True)
    m1 = manga("M1", w, 1, "X 1", 著者=[YAMADA, SATO])
    # a copy of 巻 1 that links only one guest is still a source of both
    m1b = manga("M3", w, 1, "X 1", 著者=[YAMADA], status="duplicate")
    m2 = manga("M2", w, 2, "X 2", 著者=[SATO, SUZUKI])
    novel = work("W2", "小説アンソロジー", アンソロジー=True)
    b1 = book("B1", novel, "小説アンソロジー", 1, 作家=[SATO])
    p, report, _ = run([w, novel], [m1, m1b, m2], [b1])
    e1, e2 = ("紙単行本", m1["id"]), ("紙単行本", m2["id"])
    eb = ("書籍", b1["id"])
    both = (e1, ("紙単行本", m1b["id"]))
    assert sorted(
        (c.work, c.creator, c.role, c.edition, c.sources) for c in p.credits
    ) == sorted(
        [
            (w["id"], YAMADA, "unknown", e1, both),
            (w["id"], SATO, "unknown", e1, both),
            (w["id"], SATO, "unknown", e2, (e2,)),
            (w["id"], SUZUKI, "unknown", e2, (e2,)),
            # a 書籍's 作家 is its writer: 著者 on the 体現形, not unknown
            (novel["id"], SATO, "著者", eb, (eb,)),
        ]
    )

    def line(creator, record, number, work_record):
        return (
            f"著者 {creator} on 体現形 of {record['id']} (巻次 {number}) "
            f"of anthology 著作 {work_record['id']}"
        )

    assert sorted(
        (i.source_record, i.detail) for i in kinds(report, Kind.UNKNOWN_CREDIT)
    ) == sorted(
        [
            (m1["id"], line(YAMADA, m1, 1, w)),
            (m1["id"], line(SATO, m1, 1, w)),
            (m2["id"], line(SATO, m2, 2, w)),
            (m2["id"], line(SUZUKI, m2, 2, w)),
        ]
    )


def test_illustrator_credit_is_per_edition():
    w = work("W1", "小説")
    b1 = book("B1", w, "小説 1", 1, 挿絵画家=[SUZUKI])
    b2 = book("B2", w, "小説 2", 2, 挿絵画家=[SUZUKI])
    p, report, _ = run([w], [], [b1, b2])
    r1, r2 = ("書籍", b1["id"]), ("書籍", b2["id"])
    assert sorted(
        (c.creator, c.role, c.edition or (), c.sources) for c in p.credits
    ) == [
        (SATO, "著者", (), (r1, r2)),
        (SUZUKI, "挿絵者", r1, (r1,)),
        (SUZUKI, "挿絵者", r2, (r2,)),
    ]
    assert not kinds(report, Kind.UNKNOWN_CREDIT)


def test_bunko_imprint_and_trade_novel():
    w1, w2 = work("W1", "A"), work("W2", "B")
    hero = book("B1", w1, "A", label=HERO)
    trade = book("B2", w2, "B", label=KAWADE)
    _, _, by_id = run([w1, w2], [], [hero, trade])
    assert by_id[hero["id"]].edition_type == "文庫版"
    assert by_id[trade["id"]].edition_type == "単行本"
    assert by_id[hero["id"]].巻次 == "1"
    assert by_id[hero["id"]].read_status == "unread"


# --- value mappings and fail-closed cases -------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("unread", "unread"),
        ("EN scanlation", "read in scanlation"),
        ("EN licensed", "read licensed"),
        ("日本語", "read in Japanese"),
        (None, "unread"),
    ],
)
def test_read_status_mapping(value, expected):
    w = work("W1", "X")
    m = manga("M1", w, 1, "X 1", **{"read?": value})
    _, _, by_id = run([w], [m])
    assert by_id[m["id"]].read_status == expected


def test_unknown_read_value_is_skipped():
    w = work("W1", "X")
    m = manga("M1", w, 1, "X 1", **{"read?": "half read"})
    p, report, _ = run([w], [m])
    assert p.editions == []
    [item] = kinds(report, Kind.SKIPPED)
    assert "read?" in item.detail and "half read" in item.detail


@pytest.mark.parametrize("status", [None, "lost"])
def test_missing_or_unknown_status_is_skipped(status):
    w = work("W1", "X")
    m = manga("M1", w, 1, "X 1", status=status)
    p, report, _ = run([w], [m])
    assert p.editions == []
    assert [i.source_record for i in kinds(report, Kind.SKIPPED)] == [m["id"]]


def test_isbn_conflict_is_reported():
    w = work("W1", "X")
    m = manga(
        "M1",
        w,
        1,
        "X 1",
        **{
            "Amazon page": "https://www.amazon.co.jp/dp/4063881695",
            "publisher page": "https://example.jp/9784046077240",
        },
    )
    _, report, by_id = run([w], [m])
    assert by_id[m["id"]].isbn is None
    assert [i.source_record for i in kinds(report, Kind.ISBN_CONFLICT)] == [m["id"]]


def test_unloaded_work_is_unresolved():
    w = work("W1", "")  # works.plan skips a 作品 without 原題
    m = manga("M1", w, 1, "X 1")
    p, report, _ = run([w], [m])
    assert p.editions == []
    assert [i.source_record for i in kinds(report, Kind.UNRESOLVED)] == [m["id"]]


def test_joined_edition_duplicates_original():
    """R9: grouping uses the resolved 著作, so a 新装版 作品 that joins its
    original lands on the same 体現形 as an original record of that edition."""
    original = work("W1", "X")
    edition = work("W2", "X（新装版）")
    a = manga("M1", original, 1, "X（新装版）１")
    b = manga("M2", edition, 1, "X（新装版）１")
    p, report, by_id = run([original, edition], [a, b])
    assert by_id[b["id"]].work_id == edition["id"]
    assert by_id[a["id"]].edition_type == by_id[b["id"]].edition_type == "新装版"
    assert len(p.editions) == 1 and len(p.editions[0].volumes) == 2


def test_english_novelization_is_skipped():
    w = work("W1", "X", **{"licensed?": True})
    m = manga("M1", w, 1, "X 1")
    b = book("B1", w, "X: The Novel 1", 1, label=US_LABEL)
    p, report, by_id = run([w], [m], [b])
    assert b["id"] not in by_id
    assert [i.source_record for i in kinds(report, Kind.SKIPPED)] == [b["id"]]


def test_order_does_not_decide_outcome():
    w = work("W1", "X")
    recs = [manga(f"M{i}", w, i, f"X {i}") for i in range(1, 5)]
    p1, r1, _ = run([w], recs)
    p2, r2, _ = run([w], list(reversed(recs)))
    assert p1 == p2
    assert r1.items == r2.items

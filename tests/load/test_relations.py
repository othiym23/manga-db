"""Relations between 著作: the planner and its precedence rules."""

import pytest

import relations
import works
from relations import Relation
from report import Kind, Report
from tests.load.conftest import rec

VOCAB = frozenset({"スピンオフ", "小説化", "続編"})
ORIGINAL = rec("A")["id"]
SPIN = rec("B")["id"]
EDITION = rec("D")["id"]
PART = "novel:小説 X"
NOVEL = works.work_key(ORIGINAL, PART)


def work(suffix, *links, kind=None):
    fields = {"原題": suffix}
    if links:
        fields["関連作品"] = [rec(link)["id"] for link in links]
    if kind is not None:
        fields["関連の種類"] = kind
    return rec(suffix, **fields)


def plan_of(records, keys=None, novels=()):
    p = works.WorkPlan()
    p.work_key = keys if keys is not None else {r["id"]: r["id"] for r in records}
    p.novels = list(novels)
    report = Report()
    return relations.plan(records, p, VOCAB, report), report


def kinds(report):
    return [i.kind for i in report.items]


def test_spin_off_links_to_original():
    (r,), report = plan_of([work("A"), work("B", "A", kind="スピンオフ")])
    assert r == Relation(ORIGINAL, SPIN, "スピンオフ", SPIN, "")
    assert report.items == []


def test_two_parents_are_skipped():
    out, report = plan_of([work("A"), work("C"), work("B", "A", "C", kind="続編")])
    assert out == [] and kinds(report) == [Kind.SKIPPED]


def test_unknown_category_is_skipped():
    out, report = plan_of([work("A"), work("B", "A", kind="映画化")])
    assert out == [] and kinds(report) == [Kind.SKIPPED]


def test_category_without_link_is_skipped():
    out, report = plan_of([work("B", kind="続編")])
    assert out == [] and kinds(report) == [Kind.SKIPPED]


def test_link_without_category_is_skipped_for_now():
    # Task 11 gives this case its own handling
    out, report = plan_of([work("A"), work("B", "A")])
    assert out == [] and kinds(report) == [Kind.SKIPPED]


def test_self_link_is_skipped():
    # an edition-in-name 作品 resolves to its original's 著作
    records = [work("A"), work("D", "A", kind="続編")]
    out, report = plan_of(records, {ORIGINAL: ORIGINAL, EDITION: ORIGINAL})
    assert out == [] and kinds(report) == [Kind.SKIPPED]


def test_link_to_edition_resolves_to_original():
    records = [work("A"), work("D"), work("B", "D", kind="続編")]
    keys = {ORIGINAL: ORIGINAL, EDITION: ORIGINAL, SPIN: SPIN}
    (r,), _ = plan_of(records, keys)
    assert (r.subject, r.related) == (ORIGINAL, SPIN)


def test_unplanned_link_is_unresolved():
    records = [work("A"), work("B", "A", kind="続編")]
    out, report = plan_of(records, {SPIN: SPIN})
    assert out == [] and kinds(report) == [Kind.UNRESOLVED]
    out, report = plan_of(records, {ORIGINAL: ORIGINAL})
    assert out == [] and kinds(report) == [Kind.UNRESOLVED]


def test_split_novelization_is_related():
    # the subject is the resolved work key, not the raw 作品 id
    keys = {ORIGINAL: EDITION, NOVEL: NOVEL}
    (r,), report = plan_of([work("A")], keys, [(ORIGINAL, PART)])
    assert r == Relation(EDITION, NOVEL, "小説化", ORIGINAL, PART)
    assert report.items == []


def test_owner_link_beats_automatic():
    # B's 著作 is the novel's: the owner's 続編 link and the automatic 小説化
    # relate the same pair
    keys = {ORIGINAL: ORIGINAL, SPIN: NOVEL, NOVEL: NOVEL}
    out, report = plan_of(
        [work("A"), work("B", "A", kind="続編")], keys, [(ORIGINAL, PART)]
    )
    assert [(r.designator, r.part) for r in out] == [("続編", "")]
    assert [(i.kind, i.source_record) for i in report.items] == [
        (Kind.RELATION_KEPT, ORIGINAL)
    ]


def test_reversed_owner_links_keep_lower_record():
    records = [work("A", "B", kind="続編"), work("B", "A", kind="続編")]
    out, report = plan_of(records)
    assert [(r.source_record, r.subject) for r in out] == [(ORIGINAL, SPIN)]
    assert [(i.kind, i.source_record) for i in report.items] == [
        (Kind.RELATION_KEPT, SPIN)
    ]


@pytest.mark.docker
def test_vocabulary_reads_the_designators(migrated_db):
    import psycopg

    with psycopg.connect(migrated_db) as conn:
        assert {"スピンオフ", "小説化", "続編"} <= relations.vocabulary(conn)

"""access_points.assign: collision qualifiers in sorted record-id order."""

from access_points import assign


def test_access_point_collision_gets_qualifier():
    assert assign({"recA": "山田太郎", "recB": "山田太郎"}, set()) == {
        "recA": "山田太郎",
        "recB": "山田太郎 (2)",
    }


def test_access_point_collision_with_database():
    assert assign({"recA": "X"}, {"X"}) == {"recA": "X (2)"}


def test_assignment_follows_sorted_record_id_not_dict_order():
    assert assign({"recB": "X", "recA": "X"}, set()) == {
        "recA": "X",
        "recB": "X (2)",
    }


def test_qualifier_skips_taken_values():
    assert assign({"recA": "X", "recB": "X"}, {"X", "X (2)"}) == {
        "recA": "X (3)",
        "recB": "X (4)",
    }


def test_a_qualified_name_in_the_batch_is_not_reused():
    got = assign({"recA": "X", "recB": "X", "recC": "X (2)"}, set())
    assert got == {"recA": "X", "recB": "X (2)", "recC": "X (2) (2)"}
    assert len(set(got.values())) == 3


def test_does_not_mutate_taken():
    taken = {"X"}
    assign({"recA": "X"}, taken)
    assert taken == {"X"}

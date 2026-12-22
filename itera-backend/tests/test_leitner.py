from datetime import datetime, timedelta, timezone

import pytest

from app.progress.leitner import CardState, apply_mark, first_recall, step_state

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc)


def days(n):
    return NOW + timedelta(days=n)


@pytest.mark.parametrize("mark, box, due", [("missed", 1, 1), ("partly", 1, 1), ("got", 2, 3)])
def test_first_recall(mark, box, due):
    assert first_recall(mark, NOW) == CardState(box, days(due), None)


@pytest.mark.parametrize("start, mark, box, due", [
    (2, "got", 3, 7),
    (3, "got", 4, 30),
    (3, "partly", 3, 7),
    (3, "missed", 1, 1),
])
def test_apply_mark_moves_the_card(start, mark, box, due):
    assert apply_mark(CardState(start, NOW, None), mark, NOW) == CardState(box, days(due), None)


def test_got_it_in_the_last_box_is_learned():
    assert apply_mark(CardState(4, NOW, None), "got", NOW) == CardState(4, None, NOW)


def test_a_learned_card_that_is_missed_starts_again():
    assert apply_mark(CardState(4, None, days(-9)), "missed", NOW) == CardState(1, days(1), None)


@pytest.mark.parametrize("mark", ["got", "partly"])
def test_a_learned_card_that_is_not_missed_keeps_its_date(mark):
    assert apply_mark(CardState(4, None, days(-9)), mark, NOW) == CardState(4, None, days(-9))


def test_unknown_mark():
    with pytest.raises(ValueError):
        apply_mark(CardState(1, NOW, None), "maybe", NOW)
    with pytest.raises(ValueError):
        first_recall("maybe", NOW)


@pytest.mark.parametrize("has_entries, learned, is_current, expected", [
    (False, False, False, "not_started"),
    (False, False, True, "current"),
    (True, False, False, "recalled"),
    (True, True, False, "learned"),
])
def test_step_state(has_entries, learned, is_current, expected):
    assert step_state(has_entries, learned, is_current) == expected

"""The review box: four boxes, each coming back later than the one before. No database, no clock."""
from dataclasses import dataclass
from datetime import datetime, timedelta

MARKS = ("got", "partly", "missed")
# A step counts as recalled once it has an entry with one of these. A miss alone doesn't count.
RECALLED_MARKS = ("got", "partly")
INTERVALS = {1: timedelta(days=1), 2: timedelta(days=3), 3: timedelta(days=7), 4: timedelta(days=30)}
LAST_BOX = max(INTERVALS)


@dataclass(frozen=True)
class CardState:
    box: int
    due_at: datetime | None
    learned_at: datetime | None


def apply_mark(state: CardState, mark: str, now: datetime) -> CardState:
    """Got it: one box right (learned from the last). Partly: stay. Missed: back to box 1.

    A learned card stays learned unless it is missed.
    """
    if mark not in MARKS:
        raise ValueError(f"unknown mark: {mark!r}")
    if mark == "missed":
        box = 1
    elif state.learned_at:
        return state
    elif mark == "partly":
        box = state.box
    elif state.box == LAST_BOX:
        return CardState(LAST_BOX, None, now)
    else:
        box = state.box + 1
    return CardState(box, now + INTERVALS[box], None)


def first_recall(mark: str, now: datetime) -> CardState:
    """The card enters box 1, then the mark applies once."""
    return apply_mark(CardState(1, None, None), mark, now)


def step_state(recalled: bool, learned: bool, is_current: bool) -> str:
    if learned:
        return "learned"
    if recalled:
        return "recalled"
    return "current" if is_current else "not_started"

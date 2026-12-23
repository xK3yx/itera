"""What a builder produces, before it is saved."""
import math
from dataclasses import dataclass, field

BUDGET_SLACK = 1.1


@dataclass
class StepDraft:
    title: str
    goal: str
    hours: float
    key_points: list[str]
    resources: list[dict] = field(default_factory=list)
    problem_sets: list[dict] = field(default_factory=list)
    book: dict | None = None
    videos: list[dict] = field(default_factory=list)  # live candidates, best first; not saved
    task: str = ""  # hands-on practice, used when there is nothing else to practise with; not saved as is


@dataclass
class PathwayDraft:
    kind: str
    title: str
    course_id: str | None
    steps: list[StepDraft]
    books: list[dict] = field(default_factory=list)
    before_you_start: list[dict] = field(default_factory=list)
    next_course: dict | None = None
    budget_note: str | None = None
    formal_route: dict | None = None
    formal_route_collapsed: bool = False
    videos_waiting: bool = False  # the search was cut short and a step has no video
    video_course: dict | None = None  # the best whole playlist, shown once; {} while still to be found
    pending_books: bool = False  # books still to be looked up after the steps are saved


def budget_of(weeks: int | None, hours_per_week: float | None) -> float | None:
    return weeks * hours_per_week if weeks and hours_per_week else None


def budget_note(total_hours: float, weeks: int | None, hours_per_week: float | None) -> str | None:
    """Said when the plan is more than 10 % over the learner's time."""
    budget = budget_of(weeks, hours_per_week)
    if budget is None or total_hours <= budget * BUDGET_SLACK:
        return None
    needed = math.ceil(total_hours / hours_per_week)
    return f"This plan needs about {needed} weeks at your pace, {needed - weeks} more than you asked for."

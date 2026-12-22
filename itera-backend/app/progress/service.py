"""Recording recalls and reporting where a learner is on each step."""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.pathway import Pathway, PathwayStep
from app.models.progress import RecallEntry, ReviewCard, StepCheck
from app.models.user import User
from app.pathways.service import get_pathway
from app.progress.leitner import INTERVALS, RECALLED_MARKS, CardState, apply_mark, step_state

ENTRY_FIELDS = ("id", "pathway_id", "step_id", "step_position", "step_title", "text", "built", "mark", "feedback",
                "created_at")
CARD_FIELDS = ("box", "due_at", "learned_at", "last_mark")


def entry_payload(entry: RecallEntry) -> dict:
    return {name: getattr(entry, name) for name in ENTRY_FIELDS}


def card_payload(card: ReviewCard | None) -> dict | None:
    if not card:
        return None
    return {name: getattr(card, name) for name in CARD_FIELDS} | {"first": card.first}


async def owned_pathway(db: AsyncSession, pid: str, user: User) -> Pathway:
    """The pathway with its steps. 404, not 403, for anyone else's: don't reveal it exists."""
    pathway = await get_pathway(db, pid)
    if pathway is None or str(pathway.owner_id) != str(user.id):
        raise HTTPException(status_code=404, detail="Pathway not found")
    return pathway


async def _locked_row(db: AsyncSession, model, user: User, pathway: Pathway, step: PathwayStep, **new):
    """This user's row for the step, created with `new` if missing, locked until the commit.

    Two requests at once would both see no row and both insert one, so the insert ignores the conflict
    and everyone then reads the row that won.
    """
    insert = (sqlite if db.get_bind().dialect.name == "sqlite" else postgresql).insert
    await db.execute(insert(model).values(user_id=user.id, step_id=step.id, pathway_id=pathway.id, **new)
                     .on_conflict_do_nothing(index_elements=["user_id", "step_id"]))
    return await db.get(model, (user.id, step.id), with_for_update=True, populate_existing=True)


async def record_recall(
    db: AsyncSession, pathway: Pathway, step: PathwayStep, user: User, text: str, built: str | None, mark: str,
    now: datetime,
) -> tuple[RecallEntry, ReviewCard | None]:
    """Save the journal entry and, when review is on, move the card. The caller commits."""
    entry = RecallEntry(
        id=uuid.uuid4(), user_id=user.id, pathway_id=pathway.id, step_id=step.id, step_position=step.position,
        step_title=step.title, text=text, built=built or None, mark=mark, feedback=None, created_at=now,
    )
    db.add(entry)
    card = None
    if pathway.review_enabled:
        card = await _locked_row(db, ReviewCard, user, pathway, step, box=1, last_mark=mark)
        card.first = card.due_at is None and card.learned_at is None  # never scheduled before; not stored
        state = apply_mark(CardState(card.box, card.due_at, card.learned_at), mark, now)
        card.box, card.due_at, card.learned_at = state.box, state.due_at, state.learned_at
        card.last_mark, card.updated_at = mark, now
    await db.flush()
    return entry, card


async def step_states(db: AsyncSession, pathway: Pathway, user: User) -> dict[str, dict]:
    """Keyed by step id. The current step is the first one not yet recalled."""
    def mine(model):
        return select(model).where(model.user_id == user.id, model.pathway_id == pathway.id)

    marks: dict[str, list[str]] = {}
    for entry in await db.scalars(mine(RecallEntry).order_by(RecallEntry.created_at)):
        marks.setdefault(str(entry.step_id), []).append(entry.mark)
    cards = {str(c.step_id): c for c in await db.scalars(mine(ReviewCard))}
    checks = {str(c.step_id): c.done for c in await db.scalars(mine(StepCheck))}

    states, current_taken = {}, False
    for step in sorted(pathway.steps, key=lambda s: s.position):
        key = str(step.id)
        entries, card = marks.get(key, []), cards.get(key)
        recalled = any(mark in RECALLED_MARKS for mark in entries)
        is_current = not recalled and not current_taken
        current_taken = current_taken or is_current
        states[key] = {
            "state": step_state(recalled, bool(card and card.learned_at), is_current),
            "entries": len(entries),
            "last_mark": entries[-1] if entries else None,
            "box": card.box if card else None,
            "due_at": card.due_at if card else None,
            "learned_at": card.learned_at if card else None,
            "checks": checks.get(key, []),
        }
    return states


async def pathway_progress(db: AsyncSession, pathway: Pathway, user: User) -> dict:
    return {"steps": await step_states(db, pathway, user), "review_enabled": pathway.review_enabled}


JOURNAL_FIELDS = ("id", "created_at", "pathway_id", "step_position", "step_title", "text", "built", "mark",
                  "feedback")


async def journal(db: AsyncSession, user: User, pid: str | None, before: datetime | None, limit: int) -> dict:
    """The user's entries, newest first, grouped by UTC month. `before` asks for the next page."""
    query = (select(RecallEntry, Pathway.title, PathwayStep.key_points)
             .join(Pathway, Pathway.id == RecallEntry.pathway_id)
             .outerjoin(PathwayStep, PathwayStep.id == RecallEntry.step_id)
             .where(RecallEntry.user_id == user.id))
    if pid:
        query = query.where(RecallEntry.pathway_id == pid)
    if before:
        before = before.astimezone(timezone.utc) if before.tzinfo else before.replace(tzinfo=timezone.utc)
        query = query.where(RecallEntry.created_at < before)
    rows = (await db.execute(query.order_by(RecallEntry.created_at.desc()).limit(limit + 1))).all()

    months: list[dict] = []
    for entry, title, key_points in rows[:limit]:
        month = entry.created_at.strftime("%Y-%m")
        if not months or months[-1]["month"] != month:
            months.append({"month": month, "entries": []})
        months[-1]["entries"].append({name: getattr(entry, name) for name in JOURNAL_FIELDS}
                                    | {"pathway_title": title, "key_points": key_points or []})
    return {"months": months, "next_before": rows[limit - 1][0].created_at if len(rows) > limit else None}


def due_cutoff(now: datetime, by: datetime | None) -> datetime:
    """A card counts as due if it will be by `by`, such as the end of the learner's day: at most 24 hours ahead."""
    if not by:
        return now
    by = by.astimezone(timezone.utc) if by.tzinfo else by.replace(tzinfo=timezone.utc)
    return max(now, min(by, now + timedelta(hours=24)))


async def due_cards(db: AsyncSession, user: User, now: datetime, limit: int, by: datetime | None = None) -> dict:
    """Cards to review, oldest first, with the totals per box. When none are due, when the next one will be.

    `by` is as in due_cutoff.
    """
    cutoff = due_cutoff(now, by)

    def reviewing(*columns):
        return (select(*columns).select_from(ReviewCard).join(Pathway, Pathway.id == ReviewCard.pathway_id)
                .where(ReviewCard.user_id == user.id, Pathway.review_enabled))

    def scheduled(*columns):
        return reviewing(*columns).where(ReviewCard.learned_at.is_(None))

    rows = (await db.execute(
        scheduled(ReviewCard, Pathway.title, PathwayStep)
        .join(PathwayStep, PathwayStep.id == ReviewCard.step_id)
        .where(ReviewCard.due_at <= cutoff).order_by(ReviewCard.due_at, PathwayStep.position).limit(limit)
    )).all()
    due = [{
        "pathway_id": card.pathway_id, "pathway_title": title, "step_id": card.step_id, "step_title": step.title,
        "step_position": step.position, "key_points": step.key_points, "problem_sets": step.problem_sets, "box": card.box, "due_at": card.due_at,
    } for card, title, step in rows]
    counts = {box: (cards, waiting) for box, cards, waiting in await db.execute(
        scheduled(ReviewCard.box, func.count(), func.count().filter(ReviewCard.due_at <= cutoff))
        .group_by(ReviewCard.box)
    )}
    boxes = [{"box": box, "cards": counts.get(box, (0, 0))[0], "due": counts.get(box, (0, 0))[1]} for box in INTERVALS]
    learned = await db.scalar(reviewing(func.count()).where(ReviewCard.learned_at.is_not(None)))
    next_due_at = None if due else await db.scalar(scheduled(func.min(ReviewCard.due_at)))
    return {"due": due, "next_due_at": next_due_at, "total_due": sum(b["due"] for b in boxes), "learned": learned,
            "boxes": boxes}


async def pathway_totals(db: AsyncSession, user: User, cutoff: datetime) -> dict[str, dict]:
    """Per pathway id: steps recalled and learned, and cards due by `cutoff`. Pathways with neither are absent."""
    totals: dict[str, dict] = {}

    def row(pid):
        return totals.setdefault(pid, {"recalled": 0, "learned": 0, "due": 0})

    for pid, steps in await db.execute(
        select(RecallEntry.pathway_id, func.count(RecallEntry.step_id.distinct()))
        .where(RecallEntry.user_id == user.id, RecallEntry.mark.in_(RECALLED_MARKS)).group_by(RecallEntry.pathway_id)
    ):
        row(pid)["recalled"] = steps
    for pid, learned, due in await db.execute(
        select(ReviewCard.pathway_id, func.count(ReviewCard.learned_at),
               func.count().filter(ReviewCard.learned_at.is_(None), ReviewCard.due_at <= cutoff, Pathway.review_enabled))
        .join(Pathway, Pathway.id == ReviewCard.pathway_id)
        .where(ReviewCard.user_id == user.id).group_by(ReviewCard.pathway_id)
    ):
        row(pid).update(learned=learned, due=due)
    return totals


async def set_checks(
    db: AsyncSession, pathway: Pathway, step: PathwayStep, user: User, done: list[int], merge: bool = False,
) -> list[int]:
    """Replace the step's ticks, or with `merge` add to them. The caller commits."""
    row = await _locked_row(db, StepCheck, user, pathway, step, done=[])
    row.done = sorted({*done, *(row.done if merge else [])})
    await db.flush()
    return row.done

"""Recording recalls and reporting where a learner is on each step."""
import uuid
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.pathway import Pathway, PathwayStep
from app.models.progress import RecallEntry, ReviewCard, StepCheck
from app.models.user import User
from app.pathways.service import get_pathway
from app.progress.leitner import CardState, apply_mark, first_recall, step_state

ENTRY_FIELDS = ("id", "pathway_id", "step_id", "step_position", "step_title", "text", "built", "mark", "feedback",
                "created_at")
CARD_FIELDS = ("box", "due_at", "learned_at", "last_mark")


def entry_payload(entry: RecallEntry) -> dict:
    return {name: getattr(entry, name) for name in ENTRY_FIELDS}


def card_payload(card: ReviewCard | None) -> dict | None:
    return {name: getattr(card, name) for name in CARD_FIELDS} if card else None


async def owned_pathway(db: AsyncSession, pid: str, user: User) -> Pathway:
    """The pathway with its steps. 404, not 403, for anyone else's: don't reveal it exists."""
    pathway = await get_pathway(db, pid)
    if pathway is None or str(pathway.owner_id) != str(user.id):
        raise HTTPException(status_code=404, detail="Pathway not found")
    return pathway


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
        card = await db.get(ReviewCard, (user.id, step.id))
        if card is None:
            state = first_recall(mark, now)
            card = ReviewCard(user_id=user.id, step_id=step.id, pathway_id=pathway.id)
            db.add(card)
        else:
            state = apply_mark(CardState(card.box, card.due_at, card.learned_at), mark, now)
        card.box, card.due_at, card.learned_at = state.box, state.due_at, state.learned_at
        card.last_mark, card.updated_at = mark, now
    await db.flush()
    return entry, card


async def step_states(db: AsyncSession, pathway: Pathway, user: User) -> dict[str, dict]:
    """Keyed by step id. The current step is the first one with no entries."""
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
        is_current = not entries and not current_taken
        current_taken = current_taken or is_current
        states[key] = {
            "state": step_state(bool(entries), bool(card and card.learned_at), is_current),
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

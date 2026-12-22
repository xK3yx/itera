import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import usage
from app.database import get_db
from app.middleware.auth_middleware import get_optional_user
from app.models.pathway import Pathway, PathwayStep
from app.models.progress import RecallEntry
from app.models.user import User
from app.pathways import service as pathways
from app.progress import service
from app.progress.feedback import grade
from app.schemas.progress import CheckImport, Checks, RecallRequest, ReviewSwitch
from app.services.llm_client import DailyLimitError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/progress", tags=["Progress"])

NO_MODEL = "AI feedback needs a Groq key or a local Ollama. Your self-check is saved."
FAILED = "AI feedback didn't work this time. Your self-check is saved; try again."


async def signed_in(user: User | None = Depends(get_optional_user)) -> User:
    """get_current_user answers 403 to a missing token; progress routes promise 401."""
    if user is None:
        raise HTTPException(status_code=401, detail="Sign in to track your progress",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def now() -> datetime:
    return datetime.now(timezone.utc)


def find_step(pathway: Pathway, step_id: UUID) -> PathwayStep:
    step = next((s for s in pathway.steps if str(s.id) == str(step_id)), None)
    if step is None:
        raise HTTPException(status_code=404, detail="Step not found")
    return step


@router.post("/pathways/{pid}/steps/{step_id}/recall", status_code=201)
async def recall(
    pid: str,
    step_id: UUID,
    request: RecallRequest,
    user: User = Depends(signed_in),
    db: AsyncSession = Depends(get_db),
):
    pathway = await service.owned_pathway(db, pid, user)
    step = find_step(pathway, step_id)
    if pathway.status != "ready":
        # A failed build deletes its steps, and journal entries would go with them.
        raise HTTPException(status_code=409, detail="This pathway isn't ready yet")
    entry, card = await service.record_recall(
        db, pathway, step, user, request.text, request.built, request.mark, now(),
    )
    states = await service.step_states(db, pathway, user)
    await db.commit()
    return {
        "entry": service.entry_payload(entry),
        "card": service.card_payload(card),
        "step_state": states[str(step.id)]["state"],
    }


@router.get("/pathways/{pid}")
async def read(pid: str, user: User = Depends(signed_in), db: AsyncSession = Depends(get_db)):
    return await service.pathway_progress(db, await service.owned_pathway(db, pid, user), user)


@router.put("/pathways/{pid}/steps/{step_id}/checks")
async def put_checks(pid: str, step_id: UUID, request: Checks, user: User = Depends(signed_in),
                     db: AsyncSession = Depends(get_db)):
    pathway = await service.owned_pathway(db, pid, user)
    step = find_step(pathway, step_id)
    if any(not 0 <= n < len(step.problem_sets) for n in request.done):
        raise HTTPException(status_code=422, detail="This step has no problem set with that number")
    done = await service.set_checks(db, pathway, step, user, request.done)
    await db.commit()
    return {"done": done}


@router.post("/pathways/{pid}/checks/import")
async def import_checks(pid: str, request: CheckImport, user: User = Depends(signed_in),
                        db: AsyncSession = Depends(get_db)):
    """Ticks made in the browser before signing up. Stale steps and numbers are skipped, nothing is removed."""
    pathway = await service.owned_pathway(db, pid, user)
    merged = {}
    for step in pathway.steps:
        ticks = request.steps.get(str(step.id))
        if ticks is not None:
            ticks = [n for n in ticks if 0 <= n < len(step.problem_sets)]
            merged[str(step.id)] = await service.set_checks(db, pathway, step, user, ticks, merge=True)
    await db.commit()
    return {"steps": merged}


@router.patch("/pathways/{pid}")
async def switch_review(pid: str, request: ReviewSwitch, user: User = Depends(signed_in),
                        db: AsyncSession = Depends(get_db)):
    """Cards are left as they are; the due list skips them while review is off."""
    pathway = await service.owned_pathway(db, pid, user)
    pathway.review_enabled = request.review_enabled
    await db.commit()
    return {"review_enabled": request.review_enabled}


@router.get("/review/due")
async def review_due(limit: int = Query(20, ge=1, le=50), by: datetime | None = None,
                     user: User = Depends(signed_in), db: AsyncSession = Depends(get_db)):
    return await service.due_cards(db, user, now(), limit, by)


@router.get("/journal")
async def journal(
    pathway: str | None = None,
    before: datetime | None = None,
    limit: int = Query(50, ge=1, le=100),
    user: User = Depends(signed_in),
    db: AsyncSession = Depends(get_db),
):
    return await service.journal(db, user, pathway, before, limit)


@router.post("/entries/{entry_id}/feedback")
async def feedback(entry_id: UUID, http: Request, user: User = Depends(signed_in),
                   db: AsyncSession = Depends(get_db)):
    entry = await db.scalar(select(RecallEntry).where(RecallEntry.id == entry_id, RecallEntry.user_id == user.id))
    if entry is None:
        raise HTTPException(status_code=404, detail="Entry not found")
    if entry.feedback:
        return {"feedback": entry.feedback}
    if not await pathways.llm_available():
        raise HTTPException(status_code=503, detail=NO_MODEL)
    step = await db.scalar(select(PathwayStep).where(PathwayStep.id == entry.step_id))
    if not step.key_points:
        raise HTTPException(status_code=409, detail="This step has no key points to compare with")
    ticket = await usage.allow(db, "feedback", http, user)
    await db.commit()  # hand the connection back while the model works
    try:
        entry.feedback = await grade(step.key_points, entry.text, entry.built, db=db)
    except Exception as e:  # noqa: BLE001 - whatever went wrong, the learner must be told
        logger.exception("[Feedback] entry %s failed", entry_id)
        await usage.give_back(db, ticket)
        await db.commit()  # keep the call log
        if isinstance(e, DailyLimitError):
            raise HTTPException(status_code=429, detail=str(e)) from None
        raise HTTPException(status_code=502, detail=FAILED) from None
    await db.commit()
    return {"feedback": entry.feedback}

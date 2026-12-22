from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.auth_middleware import get_optional_user
from app.models.user import User
from app.progress import service
from app.schemas.progress import RecallRequest

router = APIRouter(prefix="/api/progress", tags=["Progress"])


async def signed_in(user: User | None = Depends(get_optional_user)) -> User:
    """get_current_user answers 403 to a missing token; progress routes promise 401."""
    if user is None:
        raise HTTPException(status_code=401, detail="Sign in to track your progress",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


@router.post("/pathways/{pid}/steps/{step_id}/recall", status_code=201)
async def recall(
    pid: str,
    step_id: UUID,
    request: RecallRequest,
    user: User = Depends(signed_in),
    db: AsyncSession = Depends(get_db),
):
    pathway = await service.owned_pathway(db, pid, user)
    step = next((s for s in pathway.steps if str(s.id) == str(step_id)), None)
    if step is None:
        raise HTTPException(status_code=404, detail="Step not found")
    if pathway.status != "ready":
        # A failed build deletes its steps, and journal entries would go with them.
        raise HTTPException(status_code=409, detail="This pathway isn't ready yet")
    entry, card = await service.record_recall(
        db, pathway, step, user, request.text, request.built, request.mark, datetime.now(timezone.utc),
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

import json
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import usage
from app.database import get_db
from app.middleware.auth_middleware import get_current_user, get_optional_user
from app.models.pathway import Pathway, PathwayBook, PathwayStep, new_public_id
from app.models.user import User
from app.pathways import service
from app.pathways.stream import broadcaster
from app.progress.service import due_cutoff, pathway_progress, pathway_totals
from app.schemas.pathways import ClaimRequest, PathwayRequest

router = APIRouter(prefix="/api/pathways", tags=["Pathways"])

# The request (with the learner's background) is deliberately not here: the link is shareable.
PUBLIC_FIELDS = (
    "id", "title", "skill", "kind", "status", "error", "course_id", "before_you_start", "next_course",
    "budget_note", "formal_route", "formal_route_collapsed", "review_enabled", "source_pathway_id",
    "videos_waiting",
)


def _owns(user: User | None, pathway: Pathway) -> bool:
    return bool(user and pathway.owner_id and str(pathway.owner_id) == str(user.id))


async def _find(db: AsyncSession, pid: str) -> Pathway:
    pathway = await service.get_pathway(db, pid)
    if pathway is None:
        raise HTTPException(status_code=404, detail="Pathway not found")
    return pathway


@router.post("/", status_code=201)
async def create(
    request: PathwayRequest,
    http: Request,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        pathway = await service.create_pathway(db, request, user.id if user else None,
                                               lambda: usage.allow(db, "pathway", http, user))
    except service.NoGeneratorError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    return {"id": pathway.id, "status": pathway.status}


@router.get("/")
async def list_mine(by: datetime | None = None, user: User = Depends(get_current_user),
                    db: AsyncSession = Depends(get_db)):
    query = (select(Pathway, func.count(PathwayStep.id))
             .outerjoin(PathwayStep)
             .where(Pathway.owner_id == user.id)
             .group_by(Pathway.id)
             .order_by(Pathway.created_at.desc()))
    totals = await pathway_totals(db, user, due_cutoff(datetime.now(timezone.utc), by))
    none = {"recalled": 0, "learned": 0, "due": 0}
    return [
        {"id": p.id, "title": p.title, "skill": p.skill, "kind": p.kind, "status": p.status, "created_at": p.created_at,
         "step_count": count, **totals.get(p.id, none)}
        for p, count in (await db.execute(query)).all()
    ]


@router.post("/claim")
async def claim(request: ClaimRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        update(Pathway)
        .where(Pathway.id.in_(request.ids), Pathway.owner_id.is_(None))
        .values(owner_id=UUID(str(user.id)))
        .returning(Pathway.id)
    )
    claimed = list(result.scalars())
    await db.commit()
    return {"claimed": claimed}


@router.get("/{pid}")
async def read(pid: str, user: User | None = Depends(get_optional_user), db: AsyncSession = Depends(get_db)):
    pathway = await _find(db, pid)
    return {
        **{name: getattr(pathway, name) for name in PUBLIC_FIELDS},
        "video_course": pathway.video_course or None,
        "created_at": pathway.created_at,
        "steps": [service.step_payload(s) for s in pathway.steps],
        "books": [service.book_payload(b) for b in pathway.books],
        "books_pending": pathway.status == "ready" and broadcaster.active(pid),
        "owned_by_me": _owns(user, pathway),
        "progress": await pathway_progress(db, pathway, user) if _owns(user, pathway) else None,
    }


@router.get("/{pid}/stream")
async def stream(pid: str, db: AsyncSession = Depends(get_db)):
    await _find(db, pid)

    async def lines():
        async for event in service.event_stream(pid):
            yield ": ping\n\n" if event is None else f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"

    return StreamingResponse(lines(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/{pid}/track", status_code=201)
async def track(pid: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    source = await _find(db, pid)
    if _owns(user, source):
        raise HTTPException(status_code=409, detail="This pathway is already yours")
    if source.status != "ready":
        raise HTTPException(status_code=409, detail="This pathway isn't ready yet")

    def copy(row, model, **changes):
        columns = [c.key for c in model.__table__.columns if c.key not in ("id", "created_at", *changes)]
        return model(**{key: getattr(row, key) for key in columns}, **changes)

    new_id = new_public_id()
    # The author's background and goal stay theirs: only the skill goes with the copy.
    db.add(copy(source, Pathway, id=new_id, owner_id=user.id, source_pathway_id=source.id,
                request={"text": source.request["text"]}))
    db.add_all(copy(s, PathwayStep, pathway_id=new_id) for s in source.steps)
    db.add_all(copy(b, PathwayBook, pathway_id=new_id) for b in source.books)
    await db.commit()
    return {"id": new_id}


@router.delete("/{pid}", status_code=204)
async def remove(pid: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    pathway = await _find(db, pid)
    if not _owns(user, pathway):
        raise HTTPException(status_code=404, detail="Pathway not found")
    await db.delete(pathway)
    await db.commit()
    return Response(status_code=204)

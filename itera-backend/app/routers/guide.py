"""The optional study guide: a chat about one pathway, streamed, with its suggestions checked."""
import json
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import usage
from app.database import AsyncSessionLocal, get_db
from app.guide import context, suggest
from app.models.message import Message
from app.models.pathway import Pathway
from app.models.progress import RecallEntry
from app.models.session import Session
from app.models.user import User
from app.pathways import service as pathways
from app.progress import service as progress
from app.routers.progress import signed_in
from app.schemas.guide import GuideMessage
from app.services import llm_tracker
from app.services.llm_client import DailyLimitError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/guide", tags=["Guide"])

session_factory = AsyncSessionLocal  # the request's session is closed before the reply streams

ANSWER_TOKENS = 450  # a ceiling, well above 200 words with their links: the prompt keeps it short
NO_MODEL = "The guide needs a Groq key or a local Ollama."
FAILED = "The guide couldn't answer this time. Your question is saved; try again."
RECENT_CHECKS = 20
HISTORY = 10  # earlier messages sent along with the question

SYSTEM = """You are Itera's study guide, helping one learner with one pathway. Answer their question briefly \
and concretely, in at most 120 words, using what you are told about them below.
Write short paragraphs, lists and fenced code blocks, never tables. Write maths in plain text, such as O(n^2), \
never LaTeX.

Each step below lists its own resources and problem sets. Suggest these first, from the step the question is \
about. Name a problem set only if it is listed under that step. You are given names and links, not contents: never say what is inside a \
problem set or a page, such as the names of its exercises.
Links: give only full https URLs, either listed below or of pages you are sure exist. Never offer a link \
listed under one step as another step's lesson: if the step asked about has no link for what they want, say so.
Books: never name a book in your prose. If you recommend any, list them only in this block at the very end of \
your reply, at most 3, only ones you are sure exist:
```books
[{"title": "...", "author": "..."}]
```
"""


def _messages_query(user: User, pid: str):
    return (select(Message).join(Session, Session.id == Message.session_id)
            .where(Session.user_id == user.id, Session.pathway_id == pid))


async def _ask(db: AsyncSession, pathway: Pathway, user: User, question: str) -> tuple[uuid.UUID, list[Message], int]:
    """Save the question in the pathway's chat, created on first use. Returns (chat id, history, order).

    A last message that is this question with no answer (the reply was lost) is used again."""
    # Locked so two first questions at once can't make two chats or take the same place in one.
    await db.execute(select(Pathway.id).where(Pathway.id == pathway.id).with_for_update())
    chat = await db.scalar(select(Session).where(Session.user_id == user.id, Session.pathway_id == pathway.id)
                           .order_by(Session.created_at).limit(1))
    if chat is None:
        chat = Session(id=uuid.uuid4(), user_id=user.id, pathway_id=pathway.id, title=pathway.title)
        db.add(chat)
        await db.flush()
    history = list(await db.scalars(_messages_query(user, pathway.id).order_by(Message.order.desc()).limit(HISTORY)))
    if history and history[0].role == "user" and history[0].content == question:
        order = history.pop(0).order
    else:
        order = history[0].order + 1 if history else 1
        db.add(Message(id=uuid.uuid4(), session_id=chat.id, role="user", content=question, order=order,
                       created_at=datetime.now(timezone.utc)))
    return chat.id, history[::-1], order


def _event(kind: str, **data) -> str:
    return f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n"


async def _answer(chat_id: uuid.UUID, order: int, messages: list[dict], ticket: dict | None, own: list[dict]):
    async with session_factory() as db:
        raw, held = [], suggest.StreamFilter()
        try:
            async for chunk in llm_tracker.tracked_llm_stream(messages, call_type="guide", db=db,
                                                             max_tokens=ANSWER_TOKENS):
                raw.append(chunk)
                if shown := held.feed(chunk):
                    yield _event("token", text=shown)
        except Exception as e:  # noqa: BLE001 - the stream has started, so say it in the stream
            logger.exception("[Guide] chat %s: the model failed", chat_id)
            await usage.give_back(db, ticket)
            await db.commit()  # keep the call log
            yield _event("error", message=str(e) if isinstance(e, DailyLimitError) else FAILED)
            return
        if rest := held.flush():
            yield _event("token", text=rest)
        await db.commit()  # keep the call log, and hand the connection back while links are checked

        reply, urls, books = suggest.extract("".join(raw))
        try:
            async with suggest.new_client() as client:
                checked = await suggest.check(urls, books, client, db, own)
            await db.commit()
        except Exception:  # noqa: BLE001 - unchecked is not verified
            logger.exception("[Guide] chat %s: could not check suggestions", chat_id)
            await db.rollback()
            checked = suggest.unchecked(urls, books)
        message_id = uuid.uuid4()
        db.add(Message(id=message_id, session_id=chat_id, role="assistant", content=reply, order=order + 1,
                       suggestions=checked, created_at=datetime.now(timezone.utc)))
        await db.commit()
        yield _event("done", message_id=str(message_id), **checked)


@router.get("/available")
async def available():
    return {"available": await pathways.llm_available()}


@router.post("/pathways/{pid}")
async def ask(pid: str, request: GuideMessage, http: Request, user: User = Depends(signed_in),
              db: AsyncSession = Depends(get_db)):
    pathway = await progress.owned_pathway(db, pid, user)
    if not await pathways.llm_available():
        raise HTTPException(status_code=503, detail=NO_MODEL)
    if request.step_id and request.step_id not in {str(s.id) for s in pathway.steps}:
        raise HTTPException(status_code=404, detail="That step isn't on this pathway.")
    states = await progress.step_states(db, pathway, user)
    recent = list(await db.scalars(
        select(RecallEntry).where(RecallEntry.user_id == user.id, RecallEntry.pathway_id == pathway.id)
        .order_by(RecallEntry.created_at.desc()).limit(RECENT_CHECKS)))
    about = context.build(pathway, states, recent, request.include_notes, request.step_id)
    own = [pathways.book_payload(b) for b in pathway.books]  # read now: the session closes before the reply
    ticket = await usage.allow(db, "guide", http, user)  # before the question is saved: a refused one isn't
    try:
        chat_id, history, order = await _ask(db, pathway, user, request.message)
        messages = [
            {"role": "system", "content": f"{SYSTEM}\n{about}"},
            *({"role": m.role, "content": m.content} for m in history),
            {"role": "user", "content": request.message},
        ]
        await db.commit()
    except Exception:
        await db.rollback()
        await usage.give_back(db, ticket)
        await db.commit()
        raise
    return StreamingResponse(_answer(chat_id, order, messages, ticket, own), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/pathways/{pid}")
async def conversation(pid: str, user: User = Depends(signed_in), db: AsyncSession = Depends(get_db)):
    await progress.owned_pathway(db, pid, user)
    return [
        {"role": m.role, "content": m.content, "created_at": m.created_at, **(m.suggestions or {})}
        for m in await db.scalars(_messages_query(user, pid).order_by(Message.order, Message.created_at))
    ]

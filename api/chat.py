"""The assistant's HTTP side: conversation history, streaming answers, and confirming proposed actions."""

from __future__ import annotations

import json
import logging
from typing import Annotated, AsyncIterator, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import StringConstraints
from sqlalchemy import delete, desc, select, update

from agent import ai
from agent.agents.compliance_agent import check_production, check_scene
from agent.mcp_client import DataError, mcp
from api.auth import CurrentUser, ai_requests, audit
from mcp_server.database import AsyncSessionLocal, ChatAction, ChatMessage, ChatThread, User
from mcp_server.models import In, Out, Utc
from mcp_server.permissions import can

logger = logging.getLogger("cineops.chat")
router = APIRouter(tags=["assistant"])

HISTORY_MESSAGES = 20
ACTION_PERMISSIONS = {"check_scene": "check:run", "check_all": "check:run", "reschedule": "scene:write"}


class AskRequest(In):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    production_id: Optional[str] = None
    session_id: Optional[str] = None


class ThreadOut(Out):
    id: str
    title: str
    production_id: Optional[str]
    created_at: Utc


class MessageOut(Out):
    id: str
    role: str
    content: str
    created_at: Utc


class ActionOut(Out):
    id: str
    kind: str
    summary: str
    status: str
    result: Optional[dict]
    created_at: Utc


class ThreadDetail(ThreadOut):
    messages: list[MessageOut]
    actions: list[ActionOut]


async def _own_thread(db, thread_id: str, user: User) -> ChatThread:
    thread = await db.get(ChatThread, thread_id)
    if not thread or thread.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return thread


async def _open_thread(body: AskRequest, user: User) -> tuple[ChatThread, list[ChatMessage]]:
    """The conversation to continue, or a new one, with its recent messages. Saves the new question."""
    async with AsyncSessionLocal() as db:
        if body.session_id:
            thread = await _own_thread(db, body.session_id, user)
        else:
            production_id = body.production_id
            if production_id:
                await mcp.get(f"/productions/{production_id}")
            else:
                productions = await mcp.get("/productions")
                if not productions:
                    raise HTTPException(409, "Create a production first, so the assistant has something to look at.")
                production_id = productions[0]["id"]
            thread = ChatThread(user_id=user.id, production_id=production_id, title=body.message[:80])
            db.add(thread)
            await db.flush()
        history = (await db.execute(
            select(ChatMessage).where(ChatMessage.thread_id == thread.id)
            .order_by(desc(ChatMessage.created_at)).limit(HISTORY_MESSAGES)
        )).scalars().all()
        db.add(ChatMessage(thread_id=thread.id, role="user", content=body.message))
        await db.commit()
    return thread, list(reversed(history))


async def _answer(body: AskRequest, user: User, thread: ChatThread, history: list[ChatMessage]) -> AsyncIterator[dict]:
    """Yields text deltas, then any proposed actions. Nothing is saved for a failed answer."""
    from google.adk.agents.run_config import RunConfig, StreamingMode
    from google.adk.events import Event
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types

    from agent.agent import root_agent

    # A fresh agent session per question, rebuilt from saved messages, so any instance can answer.
    sessions = InMemorySessionService()
    session = await sessions.create_session(app_name="cineops", user_id=user.id, state={
        "user_role": user.role, "production_id": thread.production_id})
    for message in history:
        model = message.role == "assistant"
        await sessions.append_event(session, Event(
            author=root_agent.name if model else "user",
            content=types.Content(role="model" if model else "user", parts=[types.Part(text=message.content)])))

    ai.client()  # raises a clear error when no key is set up
    text, proposals = "", []
    async for event in Runner(app_name="cineops", agent=root_agent, session_service=sessions).run_async(
        user_id=user.id, session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text=body.message)]),
        run_config=RunConfig(streaming_mode=StreamingMode.SSE, max_llm_calls=8),
    ):
        if event.error_code:
            raise ai.AIError("The assistant could not answer that. Try asking in a different way.")
        proposals = event.actions.state_delta.get("proposals", proposals)
        for part in (event.content.parts if event.content else None) or []:
            if part.function_call and not event.partial:
                yield {"type": "lookup", "name": part.function_call.name}
            # Each text arrives twice: in partial pieces, then once more in full.
            if part.text and event.partial and not part.thought:
                text += part.text
                yield {"type": "text", "delta": part.text}
    if not text.strip():
        raise ai.AIError("The assistant did not produce an answer. Please try again.")

    async with AsyncSessionLocal() as db:
        db.add(ChatMessage(thread_id=thread.id, role="assistant", content=text))
        actions = [ChatAction(thread_id=thread.id, user_id=user.id, **p) for p in proposals]
        db.add_all(actions)
        await db.commit()
    for action in actions:
        yield {"type": "action", "action": ActionOut.model_validate(action).model_dump(mode="json")}


def _message_for(error: Exception) -> str:
    if isinstance(error, (ai.AIError, DataError)):
        return str(error)
    logger.error("assistant failed", exc_info=error)
    return ai.explain(error)


@router.post("/chat")
async def chat(body: AskRequest, user: CurrentUser):
    """Server-sent events: thread, text, lookup, action, then done or error."""
    ai_requests.check(user.id)
    ai_requests.hit(user.id)
    thread, history = await _open_thread(body, user)

    async def stream() -> AsyncIterator[str]:
        def event(data: dict) -> str:
            return f"data: {json.dumps(data)}\n\n"

        yield event({"type": "thread", "id": thread.id, "title": thread.title})
        try:
            async for item in _answer(body, user, thread, history):
                yield event(item)
            yield event({"type": "done"})
        except Exception as error:
            yield event({"type": "error", "message": _message_for(error)})

    return StreamingResponse(stream(), media_type="text/event-stream",
                             # no-transform: the web server would otherwise compress, and so hold back, the stream
                             headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})


@router.post("/ask")
async def ask(body: AskRequest, user: CurrentUser):
    """The same assistant without streaming, for clients of the original API."""
    ai_requests.check(user.id)
    ai_requests.hit(user.id)
    thread, history = await _open_thread(body, user)
    try:
        items = [item async for item in _answer(body, user, thread, history)]
    except Exception as error:
        raise HTTPException(503, _message_for(error)) from error
    return {"session_id": thread.id, "response": "".join(i["delta"] for i in items if i["type"] == "text"),
            "actions": [i["action"] for i in items if i["type"] == "action"]}


@router.get("/chat/threads", response_model=list[ThreadOut])
async def list_threads(user: CurrentUser):
    async with AsyncSessionLocal() as db:
        return (await db.execute(select(ChatThread).where(ChatThread.user_id == user.id)
                                 .order_by(desc(ChatThread.created_at)).limit(50))).scalars().all()


@router.get("/chat/threads/{thread_id}", response_model=ThreadDetail)
async def get_thread(thread_id: str, user: CurrentUser):
    async with AsyncSessionLocal() as db:
        thread = await _own_thread(db, thread_id, user)
        messages = (await db.execute(select(ChatMessage).where(ChatMessage.thread_id == thread_id)
                                     .order_by(ChatMessage.created_at))).scalars().all()
        actions = (await db.execute(select(ChatAction).where(ChatAction.thread_id == thread_id)
                                    .order_by(ChatAction.created_at))).scalars().all()
    return ThreadDetail(**ThreadOut.model_validate(thread).model_dump(),
                        messages=[MessageOut.model_validate(m) for m in messages],
                        actions=[ActionOut.model_validate(a) for a in actions])


@router.delete("/chat/threads/{thread_id}", status_code=204)
async def delete_thread(thread_id: str, user: CurrentUser):
    async with AsyncSessionLocal() as db:
        thread = await _own_thread(db, thread_id, user)
        await db.execute(delete(ChatAction).where(ChatAction.thread_id == thread_id))
        await db.execute(delete(ChatMessage).where(ChatMessage.thread_id == thread_id))
        await db.delete(thread)
        await db.commit()


async def _claim(action_id: str, user: User, status: str) -> ChatAction:
    """Take a pending action exactly once, even if Confirm is pressed twice."""
    async with AsyncSessionLocal() as db:
        action = await db.get(ChatAction, action_id)
        if not action or action.user_id != user.id:
            raise HTTPException(404, "Action not found")
        if status != "declined" and not can(user.role, ACTION_PERMISSIONS[action.kind]):
            raise HTTPException(403, "Your role does not allow this")
        claimed = await db.execute(update(ChatAction).where(
            ChatAction.id == action_id, ChatAction.status == "pending").values(status=status))
        await db.commit()
        if not claimed.rowcount:
            raise HTTPException(409, "This was already answered")
        await db.refresh(action)
        return action


@router.post("/chat/actions/{action_id}/confirm", response_model=ActionOut)
async def confirm_action(action_id: str, user: CurrentUser):
    action = await _claim(action_id, user, "running")
    params = action.params
    status, result = "done", None
    try:
        if action.kind == "check_scene":
            check = await check_scene(params["scene_id"], user_id=user.id, checked_by="assistant_confirmed")
            result = {k: check[k] for k in ("status", "scene_number", "violations")}
        elif action.kind == "check_all":
            checked = await check_production(params["production_id"], user_id=user.id)
            result = {k: checked[k] for k in ("total", "approved", "blocked", "error")}
        elif action.kind == "reschedule":
            scene = await mcp.put(f"/scenes/{params['scene_id']}", {"shoot_date": params["shoot_date"]})
            result = {k: scene[k] for k in ("scene_number", "shoot_date")}
    except Exception as error:
        logger.exception("confirmed action failed")
        status, result = "failed", {"error": str(error) if isinstance(error, DataError) else "This did not work."}
    async with AsyncSessionLocal() as db:
        action = await db.get(ChatAction, action_id)
        action.status, action.result = status, result
        await db.commit()
    await audit(user.id, f"assistant_{action.kind}", action_id, status=status)
    return action


@router.post("/chat/actions/{action_id}/decline", response_model=ActionOut)
async def decline_action(action_id: str, user: CurrentUser):
    return await _claim(action_id, user, "declined")

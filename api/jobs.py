"""
Long-running work (script intake, image and music generation, dailies review).

Jobs run as tasks in this process and are saved in the database, so their outcome outlives a restart.
A job cut off by a restart is marked failed at the next startup (see init_db).
shortcut: one API instance runs its own jobs, move to a task queue before scaling past one instance.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Callable, Optional

from sqlalchemy import desc, select

from agent.ai import AIError
from agent.mcp_client import DataError
from mcp_server.database import AsyncSessionLocal, Job, utcnow
from mcp_server.models import Out, Utc

logger = logging.getLogger("cineops.jobs")
_running: set[asyncio.Task] = set()


class JobOut(Out):
    id: str
    type: str
    status: str
    params: Optional[dict] = None
    result: Optional[dict] = None
    error: Optional[str] = None
    created_at: Utc
    completed_at: Optional[Utc] = None


async def _update(job_id: str, **values: Any) -> None:
    async with AsyncSessionLocal() as db:
        job = await db.get(Job, job_id)
        for key, value in values.items():
            setattr(job, key, value)
        await db.commit()


async def _run(job_id: str, work: Callable[[], Awaitable[dict]]) -> None:
    try:
        await _update(job_id, status="running")
        result = await work()
        await _update(job_id, status="complete", result=result, completed_at=utcnow())
    except asyncio.CancelledError:
        await _update(job_id, status="failed", completed_at=utcnow(),
                      error="The server restarted before this finished. Please try again.")
    except Exception as error:
        logger.exception("job failed", extra={"job_id": job_id})
        known = isinstance(error, (AIError, DataError))
        await _update(job_id, status="failed", completed_at=utcnow(),
                      error=str(error) if known else "Something went wrong on our side. Please try again.")


async def start_job(kind: str, owner_id: str, params: dict, work: Callable[[], Awaitable[dict]]) -> str:
    async with AsyncSessionLocal() as db:
        job = Job(type=kind, owner_id=owner_id, params=params)
        db.add(job)
        await db.commit()
    task = asyncio.create_task(_run(job.id, work))
    _running.add(task)  # asyncio only keeps a weak reference to tasks
    task.add_done_callback(_running.discard)
    return job.id


async def get_job(job_id: str) -> Optional[Job]:
    async with AsyncSessionLocal() as db:
        return await db.get(Job, job_id)


async def list_jobs(owner_id: Optional[str]) -> list[Job]:
    query = select(Job).order_by(desc(Job.created_at)).limit(100)
    if owner_id:
        query = query.where(Job.owner_id == owner_id)
    async with AsyncSessionLocal() as db:
        return list((await db.execute(query)).scalars())


async def stop_jobs(grace_seconds: float = 8) -> None:
    """Give running jobs a moment to finish, then mark the rest failed."""
    if _running:
        await asyncio.wait(_running, timeout=grace_seconds)
    for task in list(_running):
        task.cancel()
    await asyncio.gather(*_running, return_exceptions=True)

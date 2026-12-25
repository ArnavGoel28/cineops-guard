"""Alembic environment. Runs on the app's own connection at startup, or from `alembic upgrade head`."""

import asyncio

from alembic import context

from mcp_server.database import Base, engine


def run(connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_from_cli() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(run)


shared = context.config.attributes.get("connection")
if shared is not None:
    run(shared)
else:
    asyncio.run(run_from_cli())

"""
Sample data for trying the app:  python -m db.seed

Adds "OPERATION AGNI (sample)" with six scenes over the next two days and no safety checks, so you can run them yourself. Set
DEMO_PASSWORD to also add one account per role (admin@demo.cineops, safety@..., ad@..., dir@..., sound@...,
actor@...). Running it again changes nothing. The API runs it at startup when SEED_DEMO=true.
"""

from __future__ import annotations

import asyncio
import json
import os
from datetime import date, timedelta

from sqlalchemy import select

from api.auth import hash_password
from mcp_server.database import DATA_DIR, ActorProfile, AsyncSessionLocal, Production, Scene, User, init_db

NAME = "OPERATION AGNI (sample)"
DEMO_USERS = {
    "admin": ("admin@demo.cineops", "Dana (Admin)"),
    "safety_lead": ("safety@demo.cineops", "Alex (Safety Lead)"),
    "ad": ("ad@demo.cineops", "Jordan (1st AD)"),
    "director": ("dir@demo.cineops", "Morgan (Director)"),
    "sound": ("sound@demo.cineops", "Sam (Sound)"),
    "actor": ("actor@demo.cineops", "Riley (Actor)"),
}


async def seed_demo() -> None:
    password = os.getenv("DEMO_PASSWORD")
    async with AsyncSessionLocal() as db:
        if password:
            if len(password) < 12:
                raise ValueError("DEMO_PASSWORD must have at least 12 characters")
            for role, (email, name) in DEMO_USERS.items():
                user = (await db.execute(select(User).where(User.email == email))).scalars().first()
                if not user:
                    db.add(User(email=email, display_name=name, role=role, password_hash=await hash_password(password)))
                elif not user.password_hash:
                    user.password_hash = await hash_password(password)

        if not (await db.execute(select(Production.id).where(Production.name == NAME))).first():
            production = Production(name=NAME)
            db.add(production)
            await db.flush()
            cast: dict[str, dict] = {}
            for i, data in enumerate(json.loads((DATA_DIR / "demo_production.json").read_text(encoding="utf-8"))):
                day = date.today() + timedelta(days=1 + i // 3)  # three scenes a day, from tomorrow
                scene = Scene(production_id=production.id, shoot_date=day, **data)
                db.add(scene)
                await db.flush()
                for name in scene.characters:
                    lines = [line for line in scene.dialogue_script if line["speaker"].upper() == name.upper()]
                    cast.setdefault(name.upper(), {})[scene.id] = lines
            db.add_all(ActorProfile(production_id=production.id, character_name=name, assigned_scene_ids=list(scenes),
                                    dialogues_by_scene=scenes) for name, scenes in cast.items())
        await db.commit()


async def main() -> None:
    await init_db()
    await seed_demo()
    print(f"Sample production ready: {NAME}")
    if not os.getenv("DEMO_PASSWORD"):
        print("No sample accounts were added. Set DEMO_PASSWORD to add one per role.")


if __name__ == "__main__":
    asyncio.run(main())

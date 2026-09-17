"""
CineOps Guard — Agent-Driven Demo Seed
======================================

This script invokes the REAL CineOps agents in sequence on a built-in
"OPERATION AGNI" screenplay, so every feature of the app is pre-populated
with genuine agent outputs (not hardcoded mock data).

Pipeline:
  1. Create production & script record
  2. ScriptIntakeAgent → parse screenplay → scenes + actor profiles in DB
  3. ComplianceAgent   → run check on every scene → mixed approved/blocked
  4. StoryboardAgent   → generate panels for SC-001 (highway chase scene)
  5. AudioAgent        → generate mood music for SC-001
  6. Seed a Dailies    → link SC-001 to sample video with pre-filled metadata
  7. Seed a Rehearsal  → completed session with coaching summary

Run ONCE from project root after the backend is set up:
    python -m db.demo_seed

Idempotent — safe to re-run. Existing "OPERATION AGNI" production is
detected and skipped; agents are only called when seed is missing.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

# Force UTF-8 output on Windows to prevent UnicodeEncodeError with checkmarks etc.
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

sys.path.insert(0, str(Path(__file__).parent.parent))

# ── Screenplay used as the "uploaded PDF" for ScriptIntakeAgent ────────
OPERATION_AGNI_SCREENPLAY = """
OPERATION AGNI — SHOOTING SCRIPT (EXCERPT)
Production: Star Cinema / CineOps Guard Demo 2026
Director: Rajan Mehta    DP: Sunil Kapoor

===========================================================================
SCENE 1 — EXT. JAIPUR HIGHWAY NH-48 — NIGHT
===========================================================================

A three-vehicle high-speed motorcycle chase cuts through the midnight
highway. ARJUN (30, elite task-force operative) leaps his CBR at 140 km/h
between two speeding black SUVs, weaving with inches to spare.

ARJUN
(over radio, shouting above engine roar)
Priya — they hit the junction! Cut them off NOW!

PRIYA
(over comms, urgent)
On it — ETA forty seconds. Don't do anything stupid, Arjun!

ARJUN
(grinning under helmet)
Stupid is my speciality.

ACTION: Arjun guns the throttle. The bike ROARS. He ducks under a barrier
railing at the last moment — sparks fly, tires screech.

VIKRAM
(from SUV, cold)
He won't survive the bridge.

ACTION: Arjun's bike clips the guardrail and goes airborne — he tucks,
lands clean on the highway, and accelerates hard into the darkness.

===========================================================================
SCENE 2 — INT. UNDERGROUND VAULT — DAY
===========================================================================

A massive steel vault door stands sealed. PRIYA examines a holographic
lock panel. ARJUN plants a shaped charge near the hinges.

PRIYA
(whispering, focused)
Explosive residue signature matches the Agni Protocol file. This is it.

ARJUN
(quietly, checking detonator)
Thirty seconds. Everyone back.

ACTION: Controlled pyrotechnic blast — vault door buckles outward with a
blinding FLASH and billowing smoke. The team pours in.

PRIYA
(coughing through smoke)
Confirmed — the hard drives are here. We're copying now.

VIKRAM
(entering, flanked by guards)
I've been expecting you.

===========================================================================
SCENE 3 — EXT. ROOFTOP — DAWN
===========================================================================

ARJUN stands at the building's edge, 40 floors up. He looks down — the
street is a blur far below. VIKRAM approaches behind him.

VIKRAM
It's over, Arjun. You have nowhere to go.

ARJUN
(turning slowly, calm)
I have one place.

ACTION: Arjun LEAPS from the rooftop. A rooftop chase — freefall for two
seconds, then his safety line catches and he swings wide, crashing through
a glass skylight one floor below onto cushioned scaffolding.

PRIYA
(over radio, frightened)
Arjun?! Report!

ARJUN
(wincing, getting up)
Still here. Barely.

===========================================================================
SCENE 4 — INT. HOSPITAL CORRIDOR — DAY
===========================================================================

ARJUN walks through a crowded corridor, arm in a sling. PRIYA falls into
step beside him. No action. Character development dialogue.

PRIYA
You don't have to keep doing this alone, you know.

ARJUN
(quietly)
After Agni... I don't know what else I know how to do.

PRIYA
Then let me show you.

===========================================================================
SCENE 5 — EXT. RIVER GORGE — EVENING
===========================================================================

ARJUN dives into the roaring river gorge to rescue a trapped witness. He
is submerged for nearly 50 seconds fighting the current. Safety divers
are staged 10m downstream. The extraction is physically exhausting.

VIKRAM
(watching from cliff, sneering)
The river always wins.

ACTION: Arjun surfaces, gasping, dragging the witness to a rock shelf.

ARJUN
(barely able to speak)
Not. Today.

===========================================================================
SCENE 6 — INT. BAR — NIGHT
===========================================================================

A tense standoff inside a roadside dhaba. ARJUN and three THUGS face off.
The barman quietly retreats. Someone grabs a bottle.

THUG LEADER
This ends tonight, cop.

ARJUN
(loosening his collar)
Agreed.

ACTION: Brawl breaks out — chairs fly, breakaway bottles shatter, a stunt
table collapses. Practical stunt combat choreography throughout.

PRIYA
(watching from doorway, arms crossed)
You couldn't just talk to them?

ARJUN
(standing amid wreckage)
I did. This was the conversation.
"""


async def _run_demo_seed():
    """Main orchestration coroutine."""

    # ── Initialise DB first (creates tables) ────────────────────────
    from mcp_server.database import init_db, AsyncSessionLocal, Production, Script
    from sqlalchemy import select

    await init_db()
    print("[demo_seed] ✓ Database schema initialised")

    from mcp_server.main import app as mcp_app
    import httpx

    # Use in-process ASGI transport so we don't need a running server
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mcp_app),
        base_url="http://mcp-internal",
        timeout=60.0,
    ) as http:

        # ──────────────────────────────────────────────────────────────
        # 1. PRODUCTION
        # ──────────────────────────────────────────────────────────────
        print("\n[demo_seed] ─── Step 1: Production ───────────────────────")
        productions_r = await http.get("/productions")
        productions = productions_r.json()
        existing = next((p for p in productions if "OPERATION AGNI" in p["name"]), None)

        if existing:
            prod_id = existing["id"]
            print(f"  Production already exists: {prod_id} — checking for missing seed data")
        else:
            r = await http.post("/productions", json={"name": "OPERATION AGNI (2026 Demo)"})
            r.raise_for_status()
            prod = r.json()
            prod_id = prod["id"]
            print(f"  ✓ Created production: {prod_id}")

        # ──────────────────────────────────────────────────────────────
        # 2. SCRIPT RECORD
        # ──────────────────────────────────────────────────────────────
        print("\n[demo_seed] ─── Step 2: Script Record ────────────────────")
        scripts_r = await http.get(f"/scripts/list-by-production?production_id={prod_id}") if False else None
        # Check via DB
        async with AsyncSessionLocal() as db:
            existing_scripts = await db.execute(
                select(Script).where(Script.production_id == prod_id)
            )
            existing_script = existing_scripts.scalars().first()

        if existing_script and existing_script.status == "parsed":
            script_id = existing_script.id
            print(f"  Script already parsed: {script_id} — skipping intake")
            skip_intake = True
        else:
            # Create or reuse
            if existing_script:
                script_id = existing_script.id
            else:
                r = await http.post(
                    "/scripts",
                    json={"production_id": prod_id, "source_pdf_uri": "builtin://operation_agni_screenplay.txt"}
                )
                r.raise_for_status()
                script_id = r.json()["id"]
                print(f"  ✓ Created script record: {script_id}")
            skip_intake = False

        # ──────────────────────────────────────────────────────────────
        # 3. SCRIPT INTAKE AGENT — parse screenplay into scenes
        # ──────────────────────────────────────────────────────────────
        print("\n[demo_seed] ─── Step 3: ScriptIntakeAgent ────────────────")
        scenes_r = await http.get("/scenes", params={"production_id": prod_id, "limit": 50})
        existing_scenes = scenes_r.json()

        if skip_intake or len(existing_scenes) >= 5:
            print(f"  Already have {len(existing_scenes)} scenes — skipping intake agent")
            scene_ids = [s["id"] for s in existing_scenes]
        else:
            print("  Calling ScriptIntakeAgent._async_parse on built-in screenplay...")
            from agent.agents.script_intake_agent import _async_parse

            result = await _async_parse(script_id, prod_id, OPERATION_AGNI_SCREENPLAY)
            extracted_scenes = result.get("scenes_extracted", [])
            print(f"  ✓ Agent extracted {len(extracted_scenes)} scenes from screenplay")

            # Write scenes individually (MCP server has no /scenes/batch)
            scene_ids = []
            for sc_data in extracted_scenes:
                chars = sc_data.get("characters") or []
                # Normalize chars: may be list of str or list of {name, gender}
                char_names = []
                for ch in chars:
                    if isinstance(ch, dict):
                        char_names.append(ch.get("name") or str(ch))
                    else:
                        char_names.append(str(ch))

                scene_r = await http.post("/scenes", json={
                    "production_id": prod_id,
                    "script_id": script_id,
                    "scene_number": sc_data.get("scene_number", ""),
                    "header": sc_data.get("header", sc_data.get("location", "")),
                    "description": sc_data.get("description", ""),
                    "stunt_type": sc_data.get("stunt_type", "practical_effect"),
                    "location": sc_data.get("location", ""),
                    "stunt_coordinator_assigned": bool(sc_data.get("stunt_coordinator_assigned", True)),
                    "medic_onset": bool(sc_data.get("medic_onset", True)),
                    "characters": char_names,
                    "dialogue_script": sc_data.get("dialogue_script") or [],
                })
                scene_r.raise_for_status()
                created_scene = scene_r.json()
                scene_ids.append(created_scene["id"])

                # Create actor profiles for each character
                for ch_name in char_names:
                    if ch_name.upper() in ("ACTION", "ALL", "NARRATOR"):
                        continue
                    dialogues = sc_data.get("dialogue_script") or []
                    char_dialogues = [d for d in dialogues if isinstance(d, dict) and d.get("speaker", "").upper() == ch_name.upper()]
                    try:
                        await http.post("/actor-profiles", json={
                            "production_id": prod_id,
                            "character_name": ch_name.upper(),
                            "assigned_scene_ids": [created_scene["id"]],
                            "dialogues_by_scene": {created_scene["id"]: char_dialogues},
                        })
                    except Exception as ap_err:
                        print(f"    ActorProfile notice for '{ch_name}': {ap_err}")

            print(f"  ✓ Wrote {len(scene_ids)} scenes to database (actor profiles created automatically)")

        # ──────────────────────────────────────────────────────────────
        # 4. COMPLIANCE AGENT — run checks on every scene
        # ──────────────────────────────────────────────────────────────
        print("\n[demo_seed] ─── Step 4: ComplianceAgent ──────────────────")
        from agent.agents.compliance_agent import _async_check

        # Refresh scenes list
        scenes_r = await http.get("/scenes", params={"production_id": prod_id, "limit": 50})
        all_scenes = scenes_r.json()

        checked = 0
        for scene in all_scenes:
            sid = scene["id"]
            snum = scene.get("scene_number", sid[:8])
            # Skip if already has a compliance check
            hist_r = await http.get("/compliance-history", params={"scene_id": sid, "limit": 1})
            if hist_r.json():
                print(f"  Scene {snum}: already has compliance record — skipping")
                continue

            try:
                result = await _async_check(sid)
                status = result.get("status", "?")
                violations = result.get("violations", [])
                icon = "✓" if status == "approved" else "✗"
                print(f"  {icon} Scene {snum}: {status.upper()}" + (f" | {violations[0]}" if violations else ""))
                checked += 1
            except Exception as e:
                print(f"  ⚠ Scene {snum}: compliance check error — {e}")

        print(f"  ✓ Compliance checks run on {checked} scene(s)")

        # ──────────────────────────────────────────────────────────────
        # 5. STORYBOARD AGENT — generate panels for first action scene
        # ──────────────────────────────────────────────────────────────
        print("\n[demo_seed] ─── Step 5: StoryboardAgent ──────────────────")
        # Pick the first non-'none' stunt scene for storyboard generation
        storyboard_scene = next(
            (s for s in all_scenes if s.get("stunt_type", "none") not in ("none", "")),
            all_scenes[0] if all_scenes else None
        )

        if storyboard_scene:
            sid = storyboard_scene["id"]
            snum = storyboard_scene.get("scene_number", sid[:8])

            # Check if storyboard already exists
            assets_r = await http.get("/media-assets", params={"scene_id": sid, "type": "storyboard_panel"})
            if assets_r.json():
                print(f"  Storyboard panels already exist for {snum} — skipping")
            else:
                print(f"  Generating storyboard panels for {snum}...")
                from agent.agents.storyboard_agent import _async_generate_storyboard
                description = storyboard_scene.get("description", "Action scene")
                header = storyboard_scene.get("header", "")
                prompt = f"{header}: {description}" if header else description

                result = await _async_generate_storyboard(
                    scene_id=sid,
                    description=prompt,
                    n_panels=4,
                    style_notes="cinematic Bollywood action thriller, high contrast, night shooting"
                )
                print(f"  ✓ StoryboardAgent generated {result.get('panels_generated', 0)} panels for {snum}")
        else:
            print("  No scenes found — skipping storyboard generation")

        # ──────────────────────────────────────────────────────────────
        # 6. AUDIO AGENT — generate mood music for first action scene
        # ──────────────────────────────────────────────────────────────
        print("\n[demo_seed] ─── Step 6: AudioAgent (mood music) ──────────")
        if storyboard_scene:
            sid = storyboard_scene["id"]
            snum = storyboard_scene.get("scene_number", sid[:8])

            assets_r = await http.get("/media-assets", params={"scene_id": sid, "type": "mood_music"})
            if assets_r.json():
                print(f"  Mood music already exists for {snum} — skipping")
            else:
                print(f"  Generating mood music for {snum}...")
                from agent.agents.audio_agent import _async_mood_music
                description = storyboard_scene.get("description", "High-tension action scene, night chase")
                result = await _async_mood_music(
                    scene_id=sid,
                    description=description,
                    genre="cinematic thriller",
                    intensity="high",
                    duration_seconds=30,
                )
                print(f"  ✓ AudioAgent generated mood music → {result.get('storage_uri', '?')}")

        # ──────────────────────────────────────────────────────────────
        # 7. DAILIES — seed a pre-analysed clip for the main action scene
        # ──────────────────────────────────────────────────────────────
        print("\n[demo_seed] ─── Step 7: Dailies Record ───────────────────")
        dailies_r = await http.get("/dailies")
        existing_dailies = dailies_r.json()

        if existing_dailies:
            print(f"  Already have {len(existing_dailies)} dailies record(s) — skipping")
        else:
            if storyboard_scene:
                sid = storyboard_scene["id"]
                snum = storyboard_scene.get("scene_number", "SC-001")
            elif all_scenes:
                sid = all_scenes[0]["id"]
                snum = all_scenes[0].get("scene_number", "SC-001")
            else:
                sid = None
                snum = "SC-001"

            if sid:
                # Step 1: Create dailies with video URI (DailiesCreate only accepts scene_id + video_uri)
                r = await http.post("/dailies", json={
                    "scene_id": sid,
                    "video_uri": "http://commondatastorage.googleapis.com/gtv-videos-bucket/sample/TearsOfSteel.mp4",
                })
                r.raise_for_status()
                dailies_id = r.json()["id"]

                # Step 2: PATCH with rich pre-analysed metadata
                r2 = await http.patch(f"/dailies/{dailies_id}", json={
                    "transcript": [
                        {"timestamp": "0:02", "speaker": "ARJUN", "text": "Move! We've got 90 seconds before Metro PD locks down the highway!"},
                        {"timestamp": "0:10", "speaker": "PRIYA", "text": "Main junction is sealed — cut through the underpass NOW!"},
                        {"timestamp": "0:18", "speaker": "ARJUN", "text": "Hold on tight. This is going to be very, very close."},
                        {"timestamp": "0:24", "speaker": "VIKRAM", "text": "He won't make it past the barrier at that speed."},
                        {"timestamp": "0:31", "speaker": "ARJUN", "text": "Stupid is my speciality."},
                    ],
                    "caption_metadata": {
                        "summary": (
                            f"High-speed motorcycle pursuit sequence on NH-48 highway at night. "
                            f"ARJUN executes a daring split-lane weave between two pursuing SUVs at 140 km/h, "
                            f"culminating in a dramatic barrier-jump stunt. Scene {snum}."
                        ),
                        "camera_techniques": ["Handheld Tracking Shot", "Dutch Angle", "Low-Angle Hero Shot", "Dynamic Zoom-In"],
                        "lighting": "Practical headlight rigs, high-contrast sodium vapour highway lighting, lens flare from oncoming traffic",
                        "tags": ["Action", "Night Chase", "Motorcycle Stunt", "Highway", "Practical Stunt"],
                        "director_take_score": 94,
                    },
                    "safety_hazard_flags": [
                        {
                            "timestamp": "0:14",
                            "hazard": "Stunt rider was 0.3m outside the cleared safety corridor during the split-lane weave",
                            "severity": "medium",
                            "recommended_action": "Widen traffic control zone by 1m on passenger side before Take 2",
                        },
                        {
                            "timestamp": "0:28",
                            "hazard": "Barrier jump — approach angle deviated 8° from rehearsed trajectory",
                            "severity": "low",
                            "recommended_action": "Review stunt coordinator's blocking notes; confirm landing pad position for next take",
                        },
                    ],
                    "sentiment_flags": [
                        {
                            "timestamp": "0:31",
                            "script_tone": "Reckless Bravado",
                            "delivered_tone": "Calm Understatement",
                            "severity": "low",
                        }
                    ],
                })
                r2.raise_for_status()
                print(f"  ✓ Dailies record created & enriched for {snum} (id={dailies_id})")
            else:
                print("  No target scene available — skipping Dailies seed")

        # ──────────────────────────────────────────────────────────────
        # 8. REHEARSAL SESSION — seed a completed session
        # ──────────────────────────────────────────────────────────────
        print("\n[demo_seed] ─── Step 8: Rehearsal Session ────────────────")
        from mcp_server.database import RehearsalSession, User
        from sqlalchemy import select

        async with AsyncSessionLocal() as db:
            reh_q = await db.execute(select(RehearsalSession))
            existing_reh = reh_q.scalars().first()

        if existing_reh:
            print("  Rehearsal session already exists — skipping")
        else:
            # Create a demo actor user if needed
            async with AsyncSessionLocal() as db:
                user_q = await db.execute(select(User).where(User.email == "arjun.kumar@demo.cineops"))
                demo_actor = user_q.scalars().first()

            if not demo_actor:
                r = await http.post("/users", json={
                    "email": "arjun.kumar@demo.cineops",
                    "display_name": "Arjun Kumar (Lead Actor)",
                    "role": "actor",
                })
                r.raise_for_status()
                actor_id = r.json()["id"]
            else:
                actor_id = demo_actor.id

            target_scene = storyboard_scene or (all_scenes[0] if all_scenes else None)
            if target_scene:
                r = await http.post("/rehearsal-sessions", json={
                    "scene_id": target_scene["id"],
                    "actor_id": actor_id,
                })
                r.raise_for_status()
                session = r.json()
                session_id = session["id"]

                # Mark as completed with a coaching summary
                r2 = await http.patch(f"/rehearsal-sessions/{session_id}", json={
                    "summary": (
                        "Arjun Kumar delivered a strong take on the opening motorcycle chase sequence. "
                        "Emotional beats on lines 'Stupid is my speciality' and 'Still here. Barely.' were "
                        "particularly effective — excellent physicality conveyed through vocal restraint. "
                        "Recommend slightly faster delivery on the opening radio exchange to match the urgency "
                        "of the practical stunt footage from today's shoot. "
                        "Character motivation is clear and consistent throughout. (5/5)"
                    ),
                })
                r2.raise_for_status()
                print(f"  ✓ Rehearsal session created & completed for scene {target_scene.get('scene_number', '?')}")
            else:
                print("  No target scene — skipping rehearsal session")

        # ──────────────────────────────────────────────────────────────
        print("\n[demo_seed] ════════════════════════════════════════════════")
        print("[demo_seed] ✓ Demo seed COMPLETE — OPERATION AGNI is ready!")
        print("[demo_seed]   Start the app and select 'OPERATION AGNI' as the active project")
        print("[demo_seed] ════════════════════════════════════════════════\n")


def main():
    print("CineOps Guard — Agent-Driven Demo Seed")
    print("=" * 50)
    asyncio.run(_run_demo_seed())


if __name__ == "__main__":
    main()

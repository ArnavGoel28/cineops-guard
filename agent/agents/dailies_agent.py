"""
Dailies: watches an uploaded take and reports the transcript, possible hazards and delivery notes.

Everything here is a prompt for a person to look at a moment in the clip. It never changes a scene's
safety status.
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import List, Literal

from pydantic import BaseModel, Field

from agent import ai, storage
from agent.mcp_client import mcp

Severity = Literal["low", "medium", "high"]


class Line(BaseModel):
    timestamp: str = Field(description="Start time as M:SS")
    speaker: str
    text: str


class Hazard(BaseModel):
    timestamp: str
    hazard: str
    severity: Severity
    recommended_action: str


class ToneFlag(BaseModel):
    timestamp: str
    script_tone: str
    delivered_tone: str
    severity: Severity


class TakeSummary(BaseModel):
    summary: str
    camera_techniques: List[str]
    lighting: str
    tags: List[str]


class TakeReview(BaseModel):
    transcript: List[Line]
    caption_metadata: TakeSummary
    safety_hazard_flags: List[Hazard]
    sentiment_flags: List[ToneFlag]


def _seconds(timestamp: str) -> float:
    parts = re.findall(r"\d+(?:\.\d+)?", timestamp)
    return sum(float(p) * 60 ** i for i, p in enumerate(reversed(parts)))


def captions(transcript: list[dict]) -> str:
    """WebVTT, the format browsers can show on a video. Each line lasts until the next, at most five seconds."""
    def clock(value: float) -> str:
        return f"{int(value // 3600):02d}:{int(value % 3600 // 60):02d}:{value % 60:06.3f}"

    starts = [_seconds(line["timestamp"]) for line in transcript]
    blocks = ["WEBVTT"]
    for index, line in enumerate(transcript):
        following = next((s for s in starts[index + 1:] if s > starts[index]), starts[index] + 5)
        text = f"{line['speaker']}: {line['text']}".replace("&", "&amp;").replace("<", "&lt;")
        blocks.append(f"{clock(starts[index])} --> {clock(min(following, starts[index] + 5))}\n{text}")
    return "\n\n".join(blocks) + "\n"


async def _upload_to_gemini(client, video: Path, mime_type: str):
    file = await client.aio.files.upload(file=str(video), config={"mime_type": mime_type})
    for _ in range(60):
        state = file.state.name if file.state else "ACTIVE"
        if state == "ACTIVE":
            return file
        if state == "FAILED":
            break
        await asyncio.sleep(3)
        file = await client.aio.files.get(name=file.name)
    raise ai.AIError("Gemini could not process this video. Check that the file plays, then try again.")


async def review_take(dailies_id: str, scene_id: str, video: Path, mime_type: str) -> dict:
    scene = await mcp.get(f"/scenes/{scene_id}")
    client = ai.client()
    try:
        file = await _upload_to_gemini(client, video, mime_type)
    except ai.AIError:
        raise
    except Exception as error:
        ai.logger.exception("video upload to Gemini failed")
        raise ai.AIError(ai.explain(error)) from error

    review = (await ai.generate_json("dailies_review", [file, (
        "Review this raw take for the film crew. Report only what is visible or audible in the clip. Return empty "
        "lists when there is no dialogue, no hazard or no mismatch; do not invent examples.\n"
        "transcript: spoken lines. safety_hazard_flags: visible risks to people on set. sentiment_flags: moments "
        "where delivery clearly differs from what the scene calls for.\n"
        f"Scene as written, for comparison only: {scene['header']}. {scene['description']}"
    )], TakeReview)).model_dump()

    captions_uri = None
    if review["transcript"]:
        captions_uri = await storage.save(captions(review["transcript"]).encode(), f"captions/{dailies_id}.vtt")
    await mcp.patch(f"/dailies/{dailies_id}", {**review, "captions_uri": captions_uri})
    return {"dailies_id": dailies_id, "segments": len(review["transcript"]),
            "hazards": len(review["safety_hazard_flags"]), "tone_flags": len(review["sentiment_flags"])}

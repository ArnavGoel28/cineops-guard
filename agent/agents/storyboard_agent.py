"""Storyboard panels and VFX concept frames, generated with a Gemini image model."""

from __future__ import annotations

import asyncio
import uuid
from typing import Optional

from agent import ai, storage
from agent.mcp_client import mcp

SHOTS = ("wide establishing shot", "medium tracking shot", "close-up on the performer", "low-angle shot of the peak",
         "over-the-shoulder shot", "aftermath, wide shot")
EXTENSIONS = {"image/jpeg": "jpg", "image/webp": "webp"}


async def _image(purpose: str, prompt: str, folder: str) -> str:
    blob = ai.inline_media(await ai.generate(
        purpose, ai.IMAGE_MODEL, prompt, response_modalities=["IMAGE"],
        image_config=ai.types.ImageConfig(aspect_ratio="16:9"),
    ))
    return await storage.save(blob.data, f"{folder}/{uuid.uuid4().hex}.{EXTENSIONS.get(blob.mime_type, 'png')}")


async def generate_storyboard(scene_id: str, description: str, n_panels: int, style_notes: Optional[str]) -> dict:
    """Panels that succeed are kept. If some fail, the result says how many."""
    prompt = description + (f". Style: {style_notes}" if style_notes else "")

    async def panel(number: int) -> str:
        uri = await _image("storyboard", (
            f"Film storyboard panel {number + 1} of {n_panels}, {SHOTS[number]}, pencil and ink wash, "
            f"no text or captions: {prompt}"
        ), "storyboards")
        asset = await mcp.post("/media-assets", {
            "scene_id": scene_id, "type": "storyboard_panel", "storage_uri": uri,
            "generated_by_agent": ai.IMAGE_MODEL, "prompt_used": prompt,
        })
        return asset["id"]

    results = await asyncio.gather(*(panel(i) for i in range(n_panels)), return_exceptions=True)
    asset_ids = [r for r in results if isinstance(r, str)]
    if not asset_ids:
        raise next(r for r in results if isinstance(r, BaseException))
    return {"scene_id": scene_id, "asset_ids": asset_ids, "panels_requested": n_panels,
            "panels_generated": len(asset_ids)}


async def generate_vfx_concept(dailies_id: str, direction: str) -> dict:
    clip = await mcp.get(f"/dailies/{dailies_id}")
    scene = await mcp.get(f"/scenes/{clip['scene_id']}")
    uri = await _image("vfx_concept", (
        f"Film visual-effects concept frame, photorealistic, no text. Scene: {scene['header']}. "
        f"{scene['description']} Location: {scene['location']}. Direction from the crew: {direction}"
    ), "vfx")
    uris = [*(clip["vfx_concept_uris"] or []), uri]
    await mcp.patch(f"/dailies/{dailies_id}", {"vfx_concept_uris": uris})
    return {"dailies_id": dailies_id, "vfx_concept_uri": uri, "all_vfx_uris": uris}

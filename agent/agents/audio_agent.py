"""Reference music (Lyria) and dialogue reads (Gemini speech)."""

from __future__ import annotations

import uuid

from agent import ai, storage
from agent.mcp_client import mcp

VOICES = ("Kore", "Charon")


async def _music(prompt: str) -> str:
    response = await ai.generate("music", ai.MUSIC_MODEL, prompt, response_modalities=["AUDIO"])
    data, extension = ai.audio_file(ai.inline_media(response))
    return await storage.save(data, f"music/{uuid.uuid4().hex}.{extension}")


async def _save_asset(scene_id: str, kind: str, uri: str, model: str, prompt: str) -> dict:
    asset = await mcp.post("/media-assets", {
        "scene_id": scene_id, "type": kind, "storage_uri": uri, "generated_by_agent": model, "prompt_used": prompt,
    })
    return {"asset_id": asset["id"], "storage_uri": uri}


async def generate_mood_music(scene_id: str, description: str, genre: str, intensity: str) -> dict:
    prompt = f"Instrumental {genre} film score, {intensity} intensity: {description}"
    return await _save_asset(scene_id, "mood_music", await _music(prompt), ai.MUSIC_MODEL, prompt)


async def generate_dailies_score(dailies_id: str, genre: str) -> dict:
    clip = await mcp.get(f"/dailies/{dailies_id}")
    scene = await mcp.get(f"/scenes/{clip['scene_id']}")
    uri = await _music(f"Instrumental {genre} film score for this scene: {scene['description']}")
    await mcp.patch(f"/dailies/{dailies_id}", {"score_audio_uri": uri})
    return {"dailies_id": dailies_id, "score_audio_uri": uri, "genre": genre}


async def generate_dialogue_read(scene_id: str, lines: list[dict]) -> dict:
    """The speech model takes one voice, or exactly two."""
    speakers = list(dict.fromkeys(line["character"] for line in lines))
    if len(speakers) > len(VOICES):
        raise ai.AIError("A dialogue read can have at most two characters. Choose a shorter exchange.")
    voices = [ai.types.VoiceConfig(prebuilt_voice_config=ai.types.PrebuiltVoiceConfig(voice_name=v)) for v in VOICES]
    if len(speakers) == 1:
        speech = ai.types.SpeechConfig(voice_config=voices[0])
        text = "\n".join(line["line"] for line in lines)
    else:
        speech = ai.types.SpeechConfig(multi_speaker_voice_config=ai.types.MultiSpeakerVoiceConfig(
            speaker_voice_configs=[ai.types.SpeakerVoiceConfig(speaker=s, voice_config=v)
                                   for s, v in zip(speakers, voices)]))
        text = "\n".join(f"{line['character']}: {line['line']}" for line in lines)
    response = await ai.generate("dialogue_read", ai.TTS_MODEL, text, response_modalities=["AUDIO"],
                                 speech_config=speech)
    data, extension = ai.audio_file(ai.inline_media(response))
    uri = await storage.save(data, f"dialogue/{uuid.uuid4().hex}.{extension}")
    asset = await _save_asset(scene_id, "dialogue_read", uri, ai.TTS_MODEL, text[:2000])
    return {**asset, "lines_count": len(lines)}

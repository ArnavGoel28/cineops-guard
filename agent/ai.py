"""
One place for calls to Gemini models, so every feature handles failure the same way: it raises
AIError with a message a user can act on. Nothing here invents a stand-in result.
"""

from __future__ import annotations

import io
import logging
import os
import time
import wave
from typing import Any

from google import genai
from google.genai import types

logger = logging.getLogger("cineops.ai")

TEXT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")
MUSIC_MODEL = os.getenv("GEMINI_MUSIC_MODEL", "lyria-3-clip-preview")
TTS_MODEL = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
LIVE_MODEL = os.getenv("GEMINI_LIVE_MODEL", "gemini-3.1-flash-live-preview")

# Stunt descriptions are routinely about danger, so only high-confidence harm is blocked there.
SAFETY_SETTINGS = [
    types.SafetySetting(category=category, threshold=threshold)
    for category, threshold in (
        (types.HarmCategory.HARM_CATEGORY_HATE_SPEECH, types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE),
        (types.HarmCategory.HARM_CATEGORY_HARASSMENT, types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE),
        (types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT, types.HarmBlockThreshold.BLOCK_ONLY_HIGH),
        (types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT, types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE),
    )
]


class AIError(Exception):
    """An AI step failed. The message is safe to show to the user."""


def is_configured() -> bool:
    return bool(
        os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        or os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() in ("1", "true")
    )


def client() -> genai.Client:
    if not is_configured():
        raise AIError("AI features are off because no Gemini API key is set up. An admin can add GOOGLE_API_KEY.")
    return genai.Client(http_options=types.HttpOptions(timeout=180_000))


def explain(error: Exception) -> str:
    """Turn a provider error into something the user can act on. The original goes to the log."""
    code = getattr(error, "code", None)
    if code in (401, 403):
        return "Gemini rejected this app's API key. An admin needs to replace it."
    if code == 404:
        return "The configured Gemini model is not available to this API key. An admin needs to change it."
    if code == 429:
        return "The Gemini usage limit has been reached. Try again later."
    return "The AI service did not respond properly. Try again in a few minutes."


async def generate(purpose: str, model: str, contents: Any, **config: Any) -> types.GenerateContentResponse:
    started = time.perf_counter()
    try:
        response = await client().aio.models.generate_content(
            model=model, contents=contents,
            config=types.GenerateContentConfig(safety_settings=SAFETY_SETTINGS, **config),
        )
    except AIError:
        raise
    except Exception as error:
        logger.exception("ai call failed", extra={"purpose": purpose, "model": model})
        raise AIError(explain(error)) from error
    usage = response.usage_metadata
    logger.info("ai call", extra={
        "purpose": purpose, "model": model, "ms": round((time.perf_counter() - started) * 1000),
        "input_tokens": usage.prompt_token_count if usage else None,
        "output_tokens": usage.candidates_token_count if usage else None,
    })
    return response


async def generate_json(purpose: str, contents: Any, schema: Any) -> Any:
    """Ask for output matching a Pydantic schema and return the validated value."""
    response = await generate(purpose, TEXT_MODEL, contents,
                              response_mime_type="application/json", response_schema=schema)
    if response.parsed is None:
        raise AIError("The AI service returned an answer that could not be read. Try again.")
    return response.parsed


def inline_media(response: types.GenerateContentResponse) -> types.Blob:
    """The first generated image or audio clip in a response."""
    for candidate in response.candidates or []:
        for part in (candidate.content.parts if candidate.content else None) or []:
            if part.inline_data and part.inline_data.data:
                return part.inline_data
    raise AIError("The AI service declined to generate this. Change the description and try again.")


def audio_file(blob: types.Blob) -> tuple[bytes, str]:
    """(bytes, extension). Speech models return bare PCM samples, which no browser plays without a header."""
    mime = (blob.mime_type or "").lower()
    if "l16" in mime or "pcm" in mime:
        rate = next((int(p.split("=")[1]) for p in mime.replace(" ", "").split(";") if p.startswith("rate=")), 24_000)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            wav.writeframes(blob.data)
        return buffer.getvalue(), "wav"
    return blob.data, "mp3" if "mpeg" in mime or "mp3" in mime else "wav"



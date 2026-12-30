"""
Live rehearsal over the Gemini Live API.

The browser sends 16 kHz mono 16-bit PCM and JSON text messages; it gets back 24 kHz PCM for the scene
partner's voice, plus JSON transcript messages.
"""

from __future__ import annotations

import asyncio
from typing import AsyncIterator, Awaitable, Callable

from agent import ai

MAX_SESSION_SECONDS = 14 * 60  # the Live API ends audio sessions at 15 minutes


def partner_instructions(character: str, scene: dict) -> str:
    others = [c for c in scene["characters"] if c.upper() != character.upper()]
    lines = "\n".join(
        f"{turn.get('speaker', 'ACTION')}: {turn.get('text', '')}"
        + (f" ({turn['pause_hint']})" if turn.get("pause_hint") else "")
        for turn in scene["dialogue_script"]
    )
    return (
        f"You are a scene partner in an actor's rehearsal. The actor plays {character}. You voice "
        f"{', '.join(others) or 'every other character'}. Wait for the actor's line, then give the next scripted line "
        "in character. Follow the script's wording. If the actor asks for a line, prompt them. Stay on this scene.\n"
        f"Scene: {scene['header']}. {scene['description']}\nScript:\n{lines or '(no dialogue extracted; improvise)'}"
    )


async def run_live_session(
    character: str, scene: dict, incoming: AsyncIterator[bytes | dict],
    send_audio: Callable[[bytes], Awaitable[None]], send_event: Callable[[dict], Awaitable[None]],
) -> str:
    """Run until the actor ends the session or the time limit. Returns the transcript."""
    transcript: list[tuple[str, str]] = []

    async def heard(who: str, text: str) -> None:
        if transcript and transcript[-1][0] == who:
            transcript[-1] = (who, transcript[-1][1] + text)
        else:
            transcript.append((who, text))
        await send_event({"type": "transcript", "speaker": who, "text": text})

    config = ai.types.LiveConnectConfig(
        response_modalities=["AUDIO"], system_instruction=partner_instructions(character, scene),
        input_audio_transcription=ai.types.AudioTranscriptionConfig(),
        output_audio_transcription=ai.types.AudioTranscriptionConfig(),
    )

    async def upstream(session) -> None:
        async for message in incoming:
            if isinstance(message, bytes):
                await session.send_realtime_input(
                    audio=ai.types.Blob(data=message, mime_type="audio/pcm;rate=16000"))
            elif message.get("type") == "text" and message.get("text"):
                await heard(character, str(message["text"])[:2000])
                await session.send_realtime_input(text=str(message["text"])[:2000])

    async def downstream(session) -> None:
        while True:  # receive() ends after every turn
            async for response in session.receive():
                content = response.server_content
                if response.data:
                    await send_audio(response.data)
                if not content:
                    continue
                if content.interrupted:
                    await send_event({"type": "interrupted"})
                if content.input_transcription and content.input_transcription.text:
                    await heard(character, content.input_transcription.text)
                if content.output_transcription and content.output_transcription.text:
                    await heard("Scene partner", content.output_transcription.text)

    try:
        async with ai.client().aio.live.connect(model=ai.LIVE_MODEL, config=config) as session:
            await send_event({"type": "ready"})
            tasks = [asyncio.create_task(upstream(session)), asyncio.create_task(downstream(session))]
            done, pending = await asyncio.wait(tasks, timeout=MAX_SESSION_SECONDS,
                                               return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                task.result()
    except ai.AIError:
        raise
    except Exception as error:
        ai.logger.exception("live rehearsal failed")
        raise ai.AIError(ai.explain(error)) from error
    return "\n".join(f"{who}: {text.strip()}" for who, text in transcript)


async def coaching_notes(character: str, transcript: str) -> str:
    response = await ai.generate("rehearsal_notes", ai.TEXT_MODEL, (
        f"Give the actor playing {character} brief coaching notes on this rehearsal: missed or changed lines, pacing "
        "and tone. Base every note on the transcript. If there is too little to judge, say so.\n\n"
        f"{transcript[:20_000]}"
    ))
    if not response.text:
        raise ai.AIError("The AI service returned no notes.")
    return response.text

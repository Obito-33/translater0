"""Tamil speech generation with retries and a fallback Edge TTS voice."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

import edge_tts

PRIMARY_VOICE = "ta-IN-ValluvarNeural"
FALLBACK_VOICE = "ta-IN-PallaviNeural"
VOICES = (PRIMARY_VOICE, FALLBACK_VOICE)


async def generate_tamil_voice(text: str, output_file: str) -> str:
    cleaned_text = " ".join((text or "").replace("\x00", " ").split())
    if not cleaned_text:
        raise ValueError("Tamil voice generation received empty text.")

    destination = Path(output_file)
    destination.parent.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []

    # Try the preferred male voice twice, then the alternate Tamil voice twice.
    for voice in VOICES:
        for attempt in range(1, 3):
            temporary = destination.with_name(
                f"{destination.stem}.{voice}.{attempt}.tmp.mp3"
            )
            try:
                temporary.unlink(missing_ok=True)
                communicate = edge_tts.Communicate(
                    text=cleaned_text,
                    voice=voice,
                    rate="-10%",
                    pitch="+0Hz",
                )
                await asyncio.wait_for(communicate.save(str(temporary)), timeout=90)
                if not temporary.is_file() or temporary.stat().st_size < 100:
                    raise RuntimeError("Edge TTS returned no usable audio.")
                os.replace(temporary, destination)
                if voice != PRIMARY_VOICE:
                    print(
                        f"Primary Tamil voice unavailable; generated audio with {voice}."
                    )
                return str(destination)
            except Exception as exc:
                errors.append(f"{voice} attempt {attempt}: {type(exc).__name__}: {exc}")
                temporary.unlink(missing_ok=True)
                if attempt < 2:
                    await asyncio.sleep(attempt * 2)

    raise RuntimeError(
        "Tamil speech generation failed for both Tamil voices. "
        + " | ".join(errors[-4:])
    )


def create_voice(text: str, output_file: str) -> str:
    # Call from a worker thread when the caller already has an active event loop.
    asyncio.run(generate_tamil_voice(text, output_file))
    return output_file

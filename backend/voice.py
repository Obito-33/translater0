"""Tamil speech generation with a guaranteed configured male Edge voice."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

import edge_tts

# Valluvar is the configured Tamil male neural voice. Do not silently fall back
# to Pallavi (female) or gTTS (gender is not selectable there).
PRIMARY_VOICE = os.getenv("TAMIL_MALE_VOICE", "ta-IN-ValluvarNeural")


def _valid_audio(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 100


async def generate_tamil_voice(text: str, output_file: str) -> str:
    cleaned_text = " ".join((text or "").replace("\x00", " ").split())
    if not cleaned_text:
        raise ValueError("Tamil voice generation received empty text.")
    destination = Path(output_file)
    destination.parent.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    for attempt in range(1, 4):
        temporary = destination.with_name(f"{destination.stem}.attempt{attempt}.tmp.mp3")
        try:
            temporary.unlink(missing_ok=True)
            communicate = edge_tts.Communicate(
                text=cleaned_text, voice=PRIMARY_VOICE, rate="-5%", pitch="+0Hz"
            )
            await asyncio.wait_for(communicate.save(str(temporary)), timeout=150)
            if not _valid_audio(temporary):
                raise RuntimeError("Edge TTS returned no usable audio.")
            os.replace(temporary, destination)
            return str(destination)
        except Exception as exc:
            errors.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
            temporary.unlink(missing_ok=True)
            if attempt < 3:
                await asyncio.sleep(attempt * 3)
    raise RuntimeError(
        f"Tamil male voice {PRIMARY_VOICE} is temporarily unavailable. "
        "No female or unverified-gender fallback was used. " + " | ".join(errors)
    )


def create_voice(text: str, output_file: str) -> str:
    asyncio.run(generate_tamil_voice(text, output_file))
    return output_file

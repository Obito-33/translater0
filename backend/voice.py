"""Tamil speech generation with Edge TTS and a Google TTS fallback."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

import edge_tts
from gtts import gTTS

PRIMARY_VOICE = "ta-IN-ValluvarNeural"
FALLBACK_VOICE = "ta-IN-PallaviNeural"
VOICES = (PRIMARY_VOICE, FALLBACK_VOICE)


def _valid_audio(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 100


def _generate_gtts(text: str, destination: Path) -> None:
    """Generate Tamil audio through Google's Tamil TTS endpoint."""
    gTTS(text=text, lang="ta", slow=False).save(str(destination))


async def generate_tamil_voice(text: str, output_file: str) -> str:
    cleaned_text = " ".join((text or "").replace("\x00", " ").split())
    if not cleaned_text:
        raise ValueError("Tamil voice generation received empty text.")

    destination = Path(output_file)
    destination.parent.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []

    # Try both Microsoft Edge Tamil voices twice each.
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
                    rate=os.getenv("TAMIL_TTS_RATE", "+5%"),
                    pitch="+0Hz",
                )
                await asyncio.wait_for(communicate.save(str(temporary)), timeout=90)
                if not _valid_audio(temporary):
                    raise RuntimeError("Edge TTS returned no usable audio.")
                os.replace(temporary, destination)
                return str(destination)
            except Exception as exc:
                errors.append(f"{voice} attempt {attempt}: {type(exc).__name__}: {exc}")
                temporary.unlink(missing_ok=True)
                if attempt < 2:
                    await asyncio.sleep(attempt * 2)

    # Edge TTS can fail when its websocket endpoint is unavailable to the host.
    # gTTS is an independent provider and supports Tamil (ta).
    fallback_file = destination.with_name(f"{destination.stem}.gtts.tmp.mp3")
    try:
        fallback_file.unlink(missing_ok=True)
        await asyncio.wait_for(
            asyncio.to_thread(_generate_gtts, cleaned_text, fallback_file),
            timeout=120,
        )
        if not _valid_audio(fallback_file):
            raise RuntimeError("Google TTS returned no usable audio.")
        os.replace(fallback_file, destination)
        print("Edge TTS unavailable; generated Tamil audio with Google TTS.")
        return str(destination)
    except Exception as exc:
        errors.append(f"Google TTS fallback: {type(exc).__name__}: {exc}")
        fallback_file.unlink(missing_ok=True)

    raise RuntimeError(
        "Tamil speech generation failed with Edge TTS and Google TTS. "
        + " | ".join(errors)
    )


def create_voice(text: str, output_file: str) -> str:
    # Called from a worker thread so asyncio.run has its own event loop.
    asyncio.run(generate_tamil_voice(text, output_file))
    return output_file

"""Chunked MP3 transcription and memory-conscious Tamil audio assembly."""
from __future__ import annotations

import subprocess
from pathlib import Path

from backend.video_processor import FFMPEG, media_duration, transcribe_english


def _run(command: list[str]) -> str:
    result = subprocess.run(command, check=True, capture_output=True, text=True,
                            timeout=3600)
    return result.stdout


def transcribe_audio_in_chunks(audio_path: str, work_folder: str,
                               chunk_seconds: int = 120) -> list[dict]:
    """Decode short mono WAV windows and transcribe them one at a time."""
    duration = media_duration(audio_path)
    chunk_path = Path(work_folder) / "audio_chunk.wav"
    all_segments: list[dict] = []
    start = 0.0
    while start < duration:
        length = min(float(chunk_seconds), duration - start)
        _run([FFMPEG, "-y", "-threads", "1", "-ss", str(start), "-i", audio_path,
              "-t", str(length), "-vn", "-ac", "1", "-ar", "16000",
              "-c:a", "pcm_s16le", str(chunk_path)])
        try:
            for segment in transcribe_english(str(chunk_path)):
                all_segments.append({**segment, "start": segment["start"] + start,
                                     "end": segment["end"] + start})
        finally:
            chunk_path.unlink(missing_ok=True)
        start += length
    return all_segments


def concatenate_dubbed_segments(segments: list[dict], output_path: str,
                                work_folder: str) -> str:
    """Join Tamil speech clips, retaining short natural pauses between phrases."""
    folder = Path(work_folder)
    concat_file = folder / "tamil_concat.txt"
    silence_file = folder / "pause.mp3"
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
          "-t", "1.0", "-codec:a", "libmp3lame", "-q:a", "5", str(silence_file)])

    entries: list[Path] = []
    previous_end = 0.0
    for index, segment in enumerate(segments):
        gap = max(0.0, float(segment["start"]) - previous_end)
        if gap >= 0.45:
            pause_path = folder / f"pause_{index}.mp3"
            _run([FFMPEG, "-y", "-i", str(silence_file), "-t",
                  str(min(gap, 2.5)), "-codec:a", "libmp3lame", "-q:a", "5",
                  str(pause_path)])
            entries.append(pause_path)
        entries.append(Path(segment["path"]))
        previous_end = max(previous_end, float(segment["end"]))

    def quote(path: Path) -> str:
        return str(path.resolve()).replace("'", "'\\''")

    concat_file.write_text("".join(f"file '{quote(path)}'\n" for path in entries),
                           encoding="utf-8")
    _run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
          "-vn", "-codec:a", "libmp3lame", "-q:a", "2", output_path])
    if not Path(output_path).is_file() or Path(output_path).stat().st_size < 1024:
        raise RuntimeError("The final Tamil MP3 could not be created.")
    return output_path

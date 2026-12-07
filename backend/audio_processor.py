"""Chunked MP3 transcription and memory-conscious Tamil audio assembly."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

from backend.video_processor import FFMPEG, media_duration, transcribe_english


def _run(command: list[str]) -> str:
    result = subprocess.run(command, check=True, capture_output=True, text=True,
                            timeout=10800, env={**__import__("os").environ, "OMP_NUM_THREADS": "1"})
    return result.stdout


def transcribe_audio_in_chunks(
    audio_path: str,
    work_folder: str,
    chunk_seconds: int = 120,
    existing_segments: list[dict] | None = None,
    on_chunk_complete: Callable[[list[dict], int], None] | None = None,
) -> list[dict]:
    """Transcribe short windows sequentially and checkpoint after every window."""
    duration = media_duration(audio_path)
    chunk_path = Path(work_folder) / "audio_chunk.wav"
    all_segments: list[dict] = list(existing_segments or [])
    completed_chunks = {
        int(item["_chunk_index"]) for item in all_segments
        if item.get("_chunk_complete") and "_chunk_index" in item
    }
    start = 0.0
    chunk_index = 0
    while start < duration:
        length = min(float(chunk_seconds), duration - start)
        # Each completed window is explicitly marked; segment count is unrelated
        # to chunk count because one window can contain zero, one, or many phrases.
        if chunk_index in completed_chunks:
            start += length
            chunk_index += 1
            continue
        _run([FFMPEG, "-y", "-threads", "1", "-ss", str(start), "-i", audio_path,
              "-t", str(length), "-vn", "-ac", "1", "-ar", "16000",
              "-c:a", "pcm_s16le", str(chunk_path)])
        try:
            chunk_segments = [
                {**segment, "start": segment["start"] + start,
                 "end": segment["end"] + start, "_chunk_index": chunk_index}
                for segment in transcribe_english(str(chunk_path))
            ]
            # Mark the final row for this window, including silent windows.
            if chunk_segments:
                chunk_segments[-1]["_chunk_complete"] = True
            else:
                chunk_segments = [{"start": start, "end": start + length,
                                   "text": "", "_chunk_index": chunk_index,
                                   "_chunk_complete": True}]
            all_segments.extend(chunk_segments)
            if on_chunk_complete:
                on_chunk_complete(chunk_segments, chunk_index)
        finally:
            chunk_path.unlink(missing_ok=True)
        start += length
        chunk_index += 1
    return [segment for segment in all_segments if segment.get("text", "").strip()]


def concatenate_dubbed_segments(segments: list[dict], output_path: str,
                                work_folder: str) -> str:
    """Join Tamil speech clips and preserve natural gaps between phrases."""
    folder = Path(work_folder)
    concat_file = folder / "tamil_concat.txt"
    silence_file = folder / "pause.mp3"
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
          "-t", "1.0", "-codec:a", "libmp3lame", "-q:a", "5", str(silence_file)])

    entries: list[Path] = []
    previous_end = 0.0
    for index, segment in enumerate(segments):
        path = Path(segment["path"])
        if not path.is_file() or path.stat().st_size < 100:
            raise RuntimeError(f"Missing generated Tamil segment {index + 1}.")
        gap = max(0.0, float(segment["start"]) - previous_end)
        if gap >= 0.45:
            pause_path = folder / f"pause_{index}.mp3"
            _run([FFMPEG, "-y", "-i", str(silence_file), "-t",
                  str(min(gap, 2.5)), "-codec:a", "libmp3lame", "-q:a", "5",
                  str(pause_path)])
            entries.append(pause_path)
        entries.append(path)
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

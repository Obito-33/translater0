"""Memory-conscious video-to-Tamil processing helpers."""
from __future__ import annotations

import asyncio
import os
import subprocess
import wave
from pathlib import Path
from threading import Lock
from typing import Any
import uuid

from faster_whisper import WhisperModel
from backend.translator import translate_to_tamil
from backend.voice import create_voice

FFMPEG = os.getenv("FFMPEG_PATH", "ffmpeg")
FFPROBE = os.getenv("FFPROBE_PATH", "ffprobe")
MODEL_SIZE = os.getenv("WHISPER_MODEL", "tiny")
AUDIO_CHUNK_SECONDS = max(60, int(os.getenv("AUDIO_CHUNK_SECONDS", "120")))
_model: WhisperModel | None = None
_model_lock = Lock()


def _run(command: list[str]) -> str:
    result = subprocess.run(command, check=True, capture_output=True, text=True,
                            timeout=3600, env={**os.environ, "OMP_NUM_THREADS": "1"})
    return result.stdout


def media_duration(path: str | Path) -> float:
    output = _run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                   "-of", "default=noprint_wrappers=1:nokey=1", str(path)])
    return float(output.strip())


def transcribe_english(audio_path: str) -> list[dict[str, Any]]:
    global _model
    with _model_lock:
        if _model is None:
            _model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8",
                                  cpu_threads=1, num_workers=1)
        model = _model
    segments, _ = model.transcribe(
        audio_path, language="en", vad_filter=True, beam_size=1, best_of=1,
        condition_on_previous_text=False, temperature=0
    )
    return [{"start": float(s.start), "end": float(s.end), "text": s.text.strip()}
            for s in segments if s.text.strip()]


def transcribe_video_in_chunks(video_path: str, work_folder: str,
                               chunk_seconds: int = AUDIO_CHUNK_SECONDS) -> list[dict[str, Any]]:
    """Extract and transcribe short audio windows sequentially instead of one full WAV."""
    duration = media_duration(video_path)
    all_segments: list[dict[str, Any]] = []
    chunk_path = Path(work_folder) / "audio_chunk.wav"
    start = 0.0
    while start < duration:
        length = min(float(chunk_seconds), duration - start)
        _run([FFMPEG, "-y", "-threads", "1", "-ss", str(start), "-i", video_path,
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


async def generate_tamil_segments(segments: list[dict[str, Any]], output_folder: str) -> list[dict[str, Any]]:
    Path(output_folder).mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    for index, segment in enumerate(segments):
        tamil = await translate_to_tamil(segment["text"])
        if not tamil.strip():
            continue
        path = str(Path(output_folder) / f"tamil_{index}.mp3")
        await asyncio.to_thread(create_voice, tamil, path)
        results.append({**segment, "path": path, "translated_text": tamil.strip()})
    return results


def combine_tamil_audio_with_video(video_path: str, segments: list[dict[str, Any]], output_path: str) -> str:
    """Build one dubbed audio track sequentially; avoid a huge multi-input FFmpeg filter graph."""
    if not segments:
        raise ValueError("No English speech was detected, so no Tamil audio could be created.")

    duration = media_duration(video_path)
    sample_rate, sample_width = 24000, 2
    timeline_path = str(Path(output_path).with_name("tamil_timeline.wav"))
    silence = b"\\x00" * (sample_rate * sample_width)
    cursor = 0.0

    with wave.open(timeline_path, "wb") as timeline:
        timeline.setnchannels(1)
        timeline.setsampwidth(sample_width)
        timeline.setframerate(sample_rate)
        for segment in segments:
            start = max(float(segment["start"]), cursor)
            if start >= duration:
                break
            gap_frames = max(0, round((start - cursor) * sample_rate))
            while gap_frames:
                frames = min(gap_frames, sample_rate)
                timeline.writeframesraw(silence[:frames * sample_width])
                gap_frames -= frames

            decoded = subprocess.run(
                [FFMPEG, "-v", "error", "-threads", "1", "-i", segment["path"],
                 "-f", "s16le", "-acodec", "pcm_s16le", "-ac", "1",
                 "-ar", str(sample_rate), "pipe:1"],
                check=True, capture_output=True, timeout=300,
                env={**os.environ, "OMP_NUM_THREADS": "1"}
            ).stdout
            decoded = decoded[:max(0, int((duration - start) * sample_rate) * sample_width)]
            timeline.writeframesraw(decoded)
            cursor = start + len(decoded) / (sample_rate * sample_width)

        remaining = max(0, round((duration - cursor) * sample_rate))
        while remaining:
            frames = min(remaining, sample_rate)
            timeline.writeframesraw(silence[:frames * sample_width])
            remaining -= frames

    _run([FFMPEG, "-y", "-threads", "1", "-i", video_path, "-i", timeline_path,
          "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "ultrafast",
          "-crf", "24", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
          "-t", str(duration), "-movflags", "+faststart", output_path])

    streams = _run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_type",
                    "-of", "csv=p=0", output_path]).splitlines()
    if "video" not in streams or "audio" not in streams:
        raise RuntimeError("The generated MP4 is missing a video or audio stream.")
    if abs(media_duration(output_path) - duration) > max(2.0, duration * 0.02):
        raise RuntimeError("The generated MP4 duration differs unexpectedly from the source.")
    return output_path


def create_video_workspace(root: str) -> tuple[str, str]:
    job_id = str(uuid.uuid4())
    folder = str(Path(root) / job_id)
    Path(folder).mkdir(parents=True, exist_ok=False)
    return job_id, folder

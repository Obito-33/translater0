"""Video-to-Tamil processing helpers."""
from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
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
_model: WhisperModel | None = None
_model_lock = Lock()


def _run(command: list[str]) -> str:
    result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=3600)
    return result.stdout


def media_duration(path: str | Path) -> float:
    output = _run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                   "-of", "default=noprint_wrappers=1:nokey=1", str(path)])
    return float(output.strip())


def extract_audio(video_path: str, audio_path: str) -> None:
    _run([FFMPEG, "-y", "-i", video_path, "-vn", "-ac", "1", "-ar", "16000",
          "-c:a", "pcm_s16le", audio_path])


def transcribe_english(audio_path: str) -> list[dict[str, Any]]:
    global _model
    with _model_lock:
        if _model is None:
            _model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")
        model = _model
    segments, _ = model.transcribe(audio_path, language="en", vad_filter=True, beam_size=1)
    return [{"start": float(s.start), "end": float(s.end), "text": s.text.strip()}
            for s in segments if s.text.strip()]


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
    if not segments:
        raise ValueError("No English speech was detected, so no Tamil audio could be created.")
    duration = media_duration(video_path)
    command = [FFMPEG, "-y", "-i", video_path]
    for segment in segments:
        command += ["-i", segment["path"]]

    # Measure generated speech and place every segment after the previous one if
    # its translation runs long. This prevents overlap; the last clip is bounded
    # to the original video duration, and video itself is never shortened.
    cursor = 0.0
    filters: list[str] = []
    labels: list[str] = []
    for index, segment in enumerate(segments):
        clip_duration = media_duration(segment["path"])
        start = max(float(segment["start"]), cursor)
        cursor = start + clip_duration
        if start >= duration:
            continue
        delay = max(0, round(start * 1000))
        label = f"a{index}"
        filters.append(f"[{index + 1}:a]adelay={delay}:all=1,apad,atrim=duration={duration}[{label}]")
        labels.append(f"[{label}]")
    if not labels:
        raise ValueError("Generated Tamil speech falls outside the video duration.")
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:duration=longest:normalize=0,atrim=duration={duration}[aout]")
    command += ["-filter_complex", ";".join(filters), "-map", "0:v:0", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", str(duration),
                "-movflags", "+faststart", "-shortest", output_path]
    _run(command)

    # Confirm both streams exist and the output duration is close to the source.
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

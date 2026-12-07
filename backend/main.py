"""FastAPI service for authorized English-to-Tamil video dubbing."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from threading import Lock

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask

from backend.translator import translate_to_tamil
from backend.video_processor import (
    combine_tamil_audio_with_video, create_video_workspace,
    transcribe_video_in_chunks,
)
from backend.audio_processor import transcribe_audio_in_chunks, concatenate_dubbed_segments
from backend.voice import create_voice

TEMP_ROOT = Path(os.getenv("TEMP_DIR", "/tmp/jesus-translator"))
TEMP_ROOT.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "200")) * 1024 * 1024
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv"}
ALLOWED_MIME = {"video/mp4", "video/quicktime", "video/webm", "video/x-matroska",
                "application/octet-stream"}
ALLOWED_AUDIO_MIME = {"audio/mpeg", "audio/mp3", "audio/x-mpeg", "audio/mpeg3",
                      "audio/x-mpeg-3", "application/octet-stream"}
MAX_AUDIO_UPLOAD_BYTES = int(os.getenv("MAX_AUDIO_UPLOAD_MB", "200")) * 1024 * 1024
jobs: dict[str, dict] = {}
jobs_lock = Lock()
processing_lock = asyncio.Semaphore(1)

app = FastAPI(title="JESUS TRANSLATOR API",
              description="Translate authorized English videos into Modern Tamil.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])


class TranslationRequest(BaseModel):
    text: str


@app.on_event("startup")
async def resume_interrupted_audio_jobs() -> None:
    """Resume checkpointed MP3 jobs when their source files are on persistent storage."""
    for job_id, job in list(jobs.items()):
        if (job.get("status") == "queued" and job.get("output_type") == "audio"
                and Path(job.get("input_path", "")).is_file()):
            asyncio.create_task(run_audio_job(job_id))


def _persist_job(job: dict) -> None:
    """Best-effort job state persistence on the instance filesystem."""
    folder = Path(job["folder"])
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "job.json"
    temporary = folder / "job.json.tmp"
    temporary.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, target)


def _restore_jobs() -> None:
    """Restore jobs and re-queue resumable MP3 work after process restarts."""
    for state_file in TEMP_ROOT.glob("*/job.json"):
        try:
            job = json.loads(state_file.read_text(encoding="utf-8"))
            if job.get("status") in {"queued", "processing"}:
                source_exists = Path(job.get("input_path", "")).is_file()
                if job.get("output_type") == "audio" and source_exists:
                    job.update(
                        status="queued",
                        stage="Recovering interrupted MP3 job",
                        error=None,
                        message="The server restarted. Resuming from the last saved checkpoint."
                    )
                else:
                    job.update(
                        status="failed",
                        stage="Interrupted",
                        error="The server restarted and this job cannot be resumed. Please upload it again.",
                        message="Processing was interrupted. The uploaded file may not be available."
                    )
                _persist_job(job)
            jobs[job["job_id"]] = job
        except Exception as exc:
            print(f"Could not restore job state from {state_file}: {exc}")


_restore_jobs()


def set_job(job_id: str, **changes) -> None:
    with jobs_lock:
        job = jobs[job_id]
        job.update(changes)
        try:
            _persist_job(job)
        except Exception as exc:
            print(f"Could not persist job {job_id}: {exc}")


def remove_expired_jobs() -> None:
    cutoff = time.time() - 24 * 60 * 60
    expired = []
    with jobs_lock:
        for job_id, job in list(jobs.items()):
            if job["status"] in {"completed", "failed"} and job["created_at"] < cutoff:
                expired.append(job["folder"])
                del jobs[job_id]
    for folder in expired:
        shutil.rmtree(folder, ignore_errors=True)


WEB_ROOT = Path(__file__).resolve().parent.parent

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(WEB_ROOT / "index.html", media_type="text/html")

@app.get("/style.css", include_in_schema=False)
def website_styles():
    return FileResponse(WEB_ROOT / "style.css", media_type="text/css")

@app.get("/script.js", include_in_schema=False)
def website_script():
    return FileResponse(WEB_ROOT / "script.js", media_type="application/javascript")


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/api/test-voice")
async def test_voice():
    folder = tempfile.mkdtemp(prefix="voice-", dir=TEMP_ROOT)
    output_file = str(Path(folder) / "tamil-test.mp3")
    try:
        await asyncio.to_thread(create_voice, "வணக்கம்! இது தமிழ் குரல் சோதனை.", output_file)
        return FileResponse(output_file, media_type="audio/mpeg",
                            filename="jesus-translator-tamil-voice.mp3",
                            background=BackgroundTask(shutil.rmtree, folder, ignore_errors=True))
    except Exception as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(status_code=502, detail=f"Tamil voice generation failed: {exc}")


@app.post("/api/test-translation")
async def test_translation(request: TranslationRequest):
    try:
        return {"translated_text": await translate_to_tamil(request.text)}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Translation failed: {exc}")


@app.post("/api/translate-and-voice")
async def translate_and_voice(request: TranslationRequest):
    folder = tempfile.mkdtemp(prefix="voice-", dir=TEMP_ROOT)
    output_file = str(Path(folder) / "jesus-translator-tamil.mp3")
    try:
        tamil = await translate_to_tamil(request.text)
        await asyncio.to_thread(create_voice, tamil, output_file)
        return FileResponse(output_file, media_type="audio/mpeg", filename=Path(output_file).name,
                            background=BackgroundTask(shutil.rmtree, folder, ignore_errors=True))
    except Exception as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(status_code=502, detail=f"Translation or voice generation failed: {exc}")


async def run_job(job_id: str) -> None:
    # One active transcode protects the small CPU/memory budget of a single instance.
    async with processing_lock:
        await _process_job(job_id)


async def _process_job(job_id: str) -> None:
    folder = jobs[job_id]["folder"]
    source = jobs[job_id]["input_path"]
    try:
        set_job(job_id, status="processing", stage="Transcribing English in small chunks", progress=10,
                message="Processing audio in short chunks to reduce memory usage.")
        segments = await asyncio.to_thread(transcribe_video_in_chunks, source, folder, 120)
        if not segments:
            raise ValueError("No English speech was detected in this video.")

        total = len(segments)
        voiced = []
        for i, segment in enumerate(segments):
            set_job(job_id, stage="Translating and generating Tamil voice",
                    progress=40 + int(45 * i / total),
                    message=f"Translating speech segment {i + 1} of {total}.")
            tamil = await translate_to_tamil(segment["text"])
            if not tamil.strip():
                continue
            voice_path = str(Path(folder) / f"tamil_{i}.mp3")
            await asyncio.to_thread(create_voice, tamil, voice_path)
            voiced.append({**segment, "translated_text": tamil.strip(), "path": voice_path})
            set_job(job_id, progress=40 + int(45 * (i + 1) / total),
                    message=f"Translated and voiced segment {i + 1} of {total}.")

        set_job(job_id, stage="Combining audio and video", progress=88)
        output = str(Path(folder) / "tamil-dubbed.mp4")
        await asyncio.to_thread(combine_tamil_audio_with_video, source, voiced, output)
        set_job(job_id, status="completed", stage="Completed", progress=100,
                message="Your Tamil video is ready.", download_url=f"/api/jobs/{job_id}/download",
                output_path=output)
    except Exception as exc:
        set_job(job_id, status="failed", stage="Failed", error=str(exc),
                message="Video processing failed. Your uploaded source is retained temporarily; please try a shorter clip.")
        print(f"Job {job_id} failed: {type(exc).__name__}: {exc}")



async def run_audio_job(job_id: str) -> None:
    async with processing_lock:
        await _process_audio_job(job_id)


async def _process_audio_job(job_id: str) -> None:
    folder = jobs[job_id]["folder"]
    source = jobs[job_id]["input_path"]
    try:
        existing_segments = jobs[job_id].get("segments", [])
        transcription_complete = jobs[job_id].get("transcription_complete", False)
        if not transcription_complete:
            set_job(job_id, status="processing", stage="Transcribing English audio",
                    progress=10, message="Transcribing in short chunks and saving each completed chunk.")
            def save_transcription_chunk(chunk_segments: list[dict], chunk_index: int) -> None:
                current = list(jobs[job_id].get("segments", []))
                current.extend(chunk_segments)
                set_job(job_id, segments=current, transcription_chunk=chunk_index + 1,
                        message=f"Transcribed audio chunk {chunk_index + 1}; checkpoint saved.")
            segments = await asyncio.to_thread(
                transcribe_audio_in_chunks, source, folder, 120,
                existing_segments, save_transcription_chunk
            )
            set_job(job_id, segments=segments, transcription_complete=True)
        else:
            segments = existing_segments

        if not segments:
            raise ValueError("No English speech was detected in this MP3.")

        voiced = list(jobs[job_id].get("voiced_segments", []))
        completed_indices = {item.get("segment_index") for item in voiced
                             if Path(item.get("path", "")).is_file()}
        total = len(segments)
        for i, segment in enumerate(segments):
            if i in completed_indices:
                continue
            set_job(job_id, stage="Translating into spoken Tamil and generating male voice",
                    progress=15 + int(75 * i / total),
                    message=f"Processing speech segment {i + 1} of {total}.")
            tamil = await translate_to_tamil(segment["text"])
            if not tamil.strip():
                raise RuntimeError(f"Translation returned empty Tamil for segment {i + 1}.")
            voice_path = str(Path(folder) / f"tamil_{i}.mp3")
            await asyncio.to_thread(create_voice, tamil, voice_path)
            item = {**segment, "translated_text": tamil.strip(), "path": voice_path,
                    "segment_index": i, "speaker": "speaker_1"}
            voiced.append(item)
            set_job(job_id, voiced_segments=voiced,
                    progress=15 + int(75 * (i + 1) / total),
                    message=f"Translated and voiced segment {i + 1} of {total}; checkpoint saved.")

        if not voiced:
            raise ValueError("Tamil audio could not be generated from the detected speech.")
        voiced.sort(key=lambda item: item.get("segment_index", 0))
        set_job(job_id, stage="Joining Tamil speech into one MP3", progress=93,
                message="Combining the generated Tamil voice segments.")
        output = str(Path(folder) / "tamil-dubbed.mp3")
        await asyncio.to_thread(concatenate_dubbed_segments, voiced, output, folder)
        set_job(job_id, status="completed", stage="Completed", progress=100,
                message="Your Tamil MP3 is ready.", download_url=f"/api/audio-jobs/{job_id}/download",
                output_path=output, output_type="audio")
    except Exception as exc:
        set_job(job_id, status="failed", stage="Failed", error=str(exc),
                message="MP3 dubbing failed. Saved checkpoints are retained for diagnosis.")
        print(f"Audio job {job_id} failed: {type(exc).__name__}: {exc}")


@app.post("/api/audio-jobs", status_code=202)
async def create_audio_job(background_tasks: BackgroundTasks,
                           file: UploadFile = File(...),
                           authorized: bool = Form(...)):
    if not authorized:
        raise HTTPException(status_code=400, detail="Confirm that you own this audio or have permission to translate it.")
    filename = Path(file.filename or "").name
    extension = Path(filename).suffix.lower()
    if extension != ".mp3" or (file.content_type or "").lower() not in ALLOWED_AUDIO_MIME:
        raise HTTPException(status_code=400, detail="Upload an MP3 audio file.")
    remove_expired_jobs()
    job_id, folder = create_video_workspace(str(TEMP_ROOT))
    input_path = str(Path(folder) / "source.mp3")
    size = 0
    try:
        with open(input_path, "wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_AUDIO_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail=f"MP3 exceeds the {MAX_AUDIO_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.")
                out.write(chunk)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        await file.close()

    job = {"job_id": job_id, "status": "queued", "stage": "Upload complete",
           "progress": 5, "message": "MP3 received and queued.", "error": None,
           "download_url": None, "folder": folder, "input_path": input_path,
           "created_at": time.time(), "output_type": "audio"}
    with jobs_lock:
        jobs[job_id] = job
        _persist_job(job)
    background_tasks.add_task(run_audio_job, job_id)
    return {"job_id": job_id, "status": "queued", "progress": 5,
            "message": "MP3 received and queued."}


@app.get("/api/audio-jobs/{job_id}/download")
def download_audio_job(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Audio job not found or expired.")
        if job["status"] != "completed" or not job.get("output_path"):
            raise HTTPException(status_code=409, detail="The Tamil MP3 is not ready to download.")
        path = job["output_path"]
        folder = job["folder"]
    if not Path(path).is_file():
        raise HTTPException(status_code=404, detail="Tamil MP3 has expired or the server restarted.")
    return FileResponse(path, media_type="audio/mpeg", filename="jesus-translator-tamil.mp3",
                        background=BackgroundTask(shutil.rmtree, folder, ignore_errors=True))


@app.post("/api/jobs", status_code=202)
async def create_job(background_tasks: BackgroundTasks,
                     file: UploadFile = File(...),
                     authorized: bool = Form(...)):
    if not authorized:
        raise HTTPException(status_code=400, detail="Confirm that you own this video or have permission to translate it.")
    filename = Path(file.filename or "").name
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS or (file.content_type or "").lower() not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Upload an MP4, MOV, WebM, or MKV video.")

    remove_expired_jobs()
    job_id, folder = create_video_workspace(str(TEMP_ROOT))
    input_path = str(Path(folder) / f"source{extension}")
    size = 0
    try:
        with open(input_path, "wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail=f"Video exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.")
                out.write(chunk)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        await file.close()

    job = {"job_id": job_id, "status": "queued", "stage": "Upload complete",
           "progress": 5, "message": "Video received.", "error": None,
           "download_url": None, "folder": folder, "input_path": input_path,
           "created_at": time.time()}
    with jobs_lock:
        jobs[job_id] = job
        _persist_job(job)
    background_tasks.add_task(run_job, job_id)
    return {"job_id": job_id, "status": "queued", "progress": 5,
            "message": "Video received and queued."}


@app.post("/api/upload-video", status_code=202, include_in_schema=False)
async def upload_video(background_tasks: BackgroundTasks, file: UploadFile = File(...),
                       authorized: bool = Form(...)):
    return await create_job(background_tasks, file, authorized)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job status is unavailable. The server may have restarted, or the job may have expired.")
        return {key: job.get(key) for key in
                ("job_id", "status", "stage", "progress", "message", "error", "download_url")}


@app.get("/api/jobs/{job_id}/download")
def download_job(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found or expired.")
        if job["status"] != "completed" or not job.get("output_path"):
            raise HTTPException(status_code=409, detail="The video is not ready to download.")
        path = job["output_path"]
        folder = job["folder"]
    if not Path(path).is_file():
        raise HTTPException(status_code=404, detail="Video file has expired or the server restarted.")
    return FileResponse(path, media_type="video/mp4", filename="jesus-translator-tamil.mp4",
                        background=BackgroundTask(shutil.rmtree, folder, ignore_errors=True))

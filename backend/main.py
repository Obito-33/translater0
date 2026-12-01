
from backend.voice import create_voice
from backend.translator import translate_to_tamil

from fastapi.responses import FileResponse
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl

import os
import asyncio
import uuid
import shutil

app = FastAPI(
    title="JESUS TRANSLATOR API",
    description="English to Modern Tamil video dubbing API"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class VideoRequest(BaseModel):
    url: HttpUrl


class TranslationRequest(BaseModel):
    text: str


@app.get("/")
def home():
    return {
        "name": "JESUS TRANSLATOR",
        "message": "Backend is running",
        "source_language": "English",
        "target_language": "Modern Tamil"
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/api/test-voice")
def test_voice():
    os.makedirs("temp", exist_ok=True)
    output_file = "temp/tamil-test.mp3"

    sample_text = "வணக்கம்! இது ஜீசஸ் டிரான்ஸ்லேட்டர் தமிழ் குரல் சோதனை."

    try:
        create_voice(sample_text, output_file)
        return FileResponse(
            output_file,
            media_type="audio/mpeg",
            filename="jesus-translator-tamil-voice.mp3"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/test-translation")
async def test_translation(request: TranslationRequest):
    try:
        tamil = await translate_to_tamil(request.text)
        return {"translated_text": tamil}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/translate-and-voice")
async def translate_and_voice(request: TranslationRequest):
    try:
        tamil = await translate_to_tamil(request.text)

        os.makedirs("temp", exist_ok=True)
        output_file = f"temp/{uuid.uuid4()}.mp3"

        await asyncio.to_thread(create_voice, tamil, output_file)

        return FileResponse(
            output_file,
            media_type="audio/mpeg",
            filename="jesus-translator-tamil.mp3"
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
        
@app.post("/api/upload-video")
async def upload_video(file: UploadFile = File(...)):
    allowed_types = ["video/mp4", "video/webm", "video/quicktime"]

    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Please upload an MP4, WebM or MOV video."
        )

    os.makedirs("temp/uploads", exist_ok=True)

    extension = os.path.splitext(file.filename or "")[1].lower()

    if extension not in [".mp4", ".webm", ".mov"]:
        raise HTTPException(
            status_code=400,
            detail="Unsupported video file extension."
        )

    output_file = f"temp/uploads/{uuid.uuid4()}{extension}"

    try:
        with open(output_file, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        return {
            "message": "Video uploaded successfully",
            "filename": os.path.basename(output_file)
        }

    except Exception as e:
        if os.path.exists(output_file):
            os.remove(output_file)
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        await file.close()


@app.post("/api/jobs")
def create_job(request: VideoRequest):
    raise HTTPException(
        status_code=501,
        detail="Video processing pipeline is not connected yet."
    )


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    raise HTTPException(
        status_code=404,
        detail="Job not found."
    )

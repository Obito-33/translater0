from backend.voice import create_voice
from fastapi.responses import FileResponse
import os
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl

app = FastAPI(
    title="JESUS TRANSLATOR API",
    description="English to Modern Tamil video dubbing API"
)

# Enable connection from GitHub Pages
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

class VideoRequest(BaseModel):
    url: HttpUrl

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
    sample_text = "வணக்கம்! இது ஜீசஸ் டிரான்ஸ்லேட்டர் தமிழ் குரல் சோதனை. நீங்கள் எளிதாகப் புரிந்துகொள்ளும் வகையில் தமிழில் பேசுவோம்."

    try:
        create_voice(sample_text, output_file)
        return FileResponse(
            output_file,
            media_type="audio/mpeg",
            filename="jesus-translator-tamil-voice.mp3"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@app.post("/api/jobs")
def create_job(request: VideoRequest):
    # Video processing pipeline will be connected next.
    raise HTTPException(
        status_code=501,
        detail="Video processing is not configured yet. Backend connection is working."
    )

@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    raise HTTPException(
        status_code=404,
        detail="Job not found. Video processing pipeline is not configured yet."
    )

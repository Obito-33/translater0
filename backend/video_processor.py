
import os
import subprocess
import uuid

from faster_whisper import WhisperModel


def extract_audio(video_path, audio_path):
    command = [
        "ffmpeg",
        "-y",
        "-i", video_path,
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        audio_path
    ]

    subprocess.run(command, check=True)


def transcribe_english(audio_path):
    model = WhisperModel(
        "base",
        device="cpu",
        compute_type="int8"
    )

    segments, info = model.transcribe(
        audio_path,
        language="en",
        vad_filter=True
    )

    return [
        {
            "start": segment.start,
            "end": segment.end,
            "text": segment.text.strip()
        }
        for segment in segments
    ]


def create_video_workspace():
    job_id = str(uuid.uuid4())
    folder = os.path.join("temp", job_id)
    os.makedirs(folder, exist_ok=True)
    return job_id, folder

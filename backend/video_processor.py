
import os
import subprocess
import uuid
import asyncio
from backend.voice import create_voice
from backend.translator import translate_to_tamil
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
    
    async def generate_tamil_segments(segments, output_folder):
    os.makedirs(output_folder, exist_ok=True)

    results = []

    for index, segment in enumerate(segments):
        english_text = segment["text"].strip()

        if not english_text:
            continue

        tamil_text = await translate_to_tamil(english_text)

        output_file = os.path.join(
            output_folder,
            f"tamil_{index}.mp3"
        )

        await asyncio.to_thread(
            create_voice,
            tamil_text,
            output_file
        )

        results.append({
            "start": segment["start"],
            "end": segment["end"],
            "path": output_file,
            "text": tamil_text
        })

    return results

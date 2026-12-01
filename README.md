# JESUS TRANSLATOR

English video in, natural modern Indian Tamil dubbed MP4 out. FastAPI app, responsive browser UI, and temporary-file media pipeline.

## Supported sources

Use a direct, publicly accessible HTTP(S) .mp4 URL that permits downloading, or upload an MP4 you are permitted to use. Platform pages, login protected URLs, private links, and DRM sources are unsupported. The app does not use extractors or bypass restrictions. Request an authorized MP4 from the owner when a platform page cannot be fetched. Local/private destination IPs are rejected. Maximum duration is 60 minutes. Upload limit defaults to 1 GB.

## Processing

FFmpeg probes and extracts mono 16 kHz audio, segments it into 30 second chunks, and faster-whisper transcribes each chunk in English. Chunk offsets restore transcript positions on the full video timeline. Each utterance is translated in order through an OpenAI-compatible chat completions API and sent to a configurable Tamil TTS HTTP endpoint. FFmpeg places voice clips at transcript timestamps, mixes a quiet original audio bed, and exports MP4 retaining source visuals/resolution. Job progress is polled at /api/jobs/{id}; download at /api/jobs/{id}/download.

There are no accounts, database, or permanent object storage. Workspaces live under the OS temp directory and are removed after JOB_TTL_HOURS (default 6). The cleanup thread removes inactive jobs; downloads remain retryable until expiry.

## Setup

Requirements: Python 3.11+, FFmpeg and ffprobe on PATH, and configured translation and Tamil TTS providers. Copy .env.example to .env. Set TRANSLATION_API_KEY and TTS_API_URL. Translation endpoint expects OpenAI chat completions JSON. TTS receives JSON fields text, voice, speed and must return audio bytes. Adapt speak() in app/pipeline.py for your provider's API. Credentials stay on server.

    python -m venv .venv
    . .venv/bin/activate
    pip install -r requirements.txt
    uvicorn app.main:app --host 0.0.0.0 --port 8000

On Windows activate with .venv\Scripts\activate. Configure credentials as environment variables in the hosting service; .env is not loaded automatically.

## Docker

    docker build -t jesus-translator .
    docker run --rm -p 8000:8000 --env-file .env jesus-translator

Deploy on a VM/container with sustained CPU, RAM, disk and long request timeouts. A one-hour video can require substantial temporary disk and take hours on CPU. faster-whisper downloads its model at first use; configure a model cache for repeat deployments. Set WHISPER_MODEL, WHISPER_DEVICE and WHISPER_COMPUTE_TYPE to match hardware. Free serverless runtimes are generally unsuitable for long jobs, large uploads, FFmpeg and inference. The in-memory registry/background threads require one worker per instance; horizontal scaling needs a shared queue/state service, intentionally absent for this no-database app.

## Limits

TTS providers vary in supported voices, formats, rate limits and request shape; verify your provider. Overlong translated phrases can overlap neighboring clips. The original audio mix currently expects an audio stream; silent source videos need the filter adjusted. Users must have rights to process their uploads.

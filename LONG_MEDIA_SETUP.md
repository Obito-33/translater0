# Long audio and video setup

This app processes English speech into Tamil voice output using Faster Whisper, FFmpeg, Gemini translation, and Edge TTS with a gTTS fallback.

## Supported input

- Video: MP4, MOV, WebM, and MKV.
- Audio: MP3, M4A, WAV, FLAC, AAC, OGG, OPUS, and audio WebM.
- The default upload cap is 1024 MB per file. Set `MAX_UPLOAD_MB` and `MAX_AUDIO_UPLOAD_MB` to fit the host's request limits, free disk space, and memory.

## Speed settings

The defaults favor low cost and moderate resource use:

- `WHISPER_MODEL=tiny.en`: fast English speech recognition.
- `WHISPER_DEVICE=auto` and `WHISPER_COMPUTE_TYPE=auto`: use CUDA/float16 when a compatible CTranslate2 GPU is available; otherwise CPU/int8.
- `WHISPER_BATCH_SIZE=0`: automatically choose batch size 8 on CUDA and 1 on CPU. Larger GPU batches need more VRAM.
- `WHISPER_CPU_THREADS=2`: CPU recognition threads.
- `DUB_CONCURRENCY=2`: number of translation/voice chunks processed at once (allowed range 1–4).
- `TAMIL_TTS_RATE=+5%`: Edge TTS speaking rate; set to `+0%` for a slower delivery.

A CUDA GPU is not bundled in the default Docker image. Run on a GPU-enabled machine with a compatible CUDA/CTranslate2 environment to use GPU acceleration. On a CPU-only host, the app still works with a small model, but a one-hour recording may take longer than one hour. Compatible H.264 video is copied during final muxing to avoid spending time re-encoding the picture.

## Free service limits

The software and local inference path do not require a paid speech recognition license. Gemini translation is subject to the selected API key's free quota and rate limits. Edge TTS and its gTTS fallback require network access and can be temporarily unavailable.

Free cloud hosts can sleep, restart, enforce upload/request limits, or provide too little CPU, memory, and temporary storage for long media. In particular, a 1024 MB app upload cap does not override the hosting provider's own limits. For dependable one-hour jobs, run the container on a computer with enough free disk and memory (and a supported GPU for faster processing), or use a host with suitable resources and persistent storage. This setup cannot promise that every one-hour job will finish quickly on a free web host.

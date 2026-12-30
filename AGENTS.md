# Project Rules: yt-local-transcriber

## Hard Constraints
- Local AI only: never add Gemini, OpenAI, AssemblyAI, or any cloud transcription API.
- Audio downloads need internet; transcription runs offline after model download.
- Always support Sinhala (`si`) and multilingual auto-detect.
- Preserve UTF-8 and Sinhala Zero-Width Joiner (`\u200d`, e.g. `ශ්‍රී`, `ක්‍ර`) everywhere. Do not strip ZWJ or escape non-ASCII in JSON (`ensure_ascii=False`).
- Windows & Linux safe: use `pathlib.Path`, `windowsfilenames=True` in yt-dlp, and UTF-8 stdout setup.

## Environment & Tooling
- Python 3.11+ managed with `uv` and `.venv`.
- Keep heavy ML deps (`torch`, `transformers`, `accelerate`) in the optional `[sinhala]` extra.
- Hardware target: mid-range GPU (6 GB VRAM, e.g. GTX 1060) or CPU fallback. Default `faster-whisper` to `compute_type="int8"` and keep `vad_filter=True`.
- Require real `ffmpeg` on `PATH` and check before starting downloads.

## Coding Standards
- Load the AI model once per batch, not once per file.
- Save each video's transcript immediately after it finishes so interrupted batches keep progress.
- Guard playlist loops against `None` entries from private or deleted videos.
- Run `pytest` after code changes; tests must pass offline without GPU, internet, or FFmpeg.

## Verification Commands
- `uv run pytest`
- `uv run yt-transcribe --help`
- `uv run yt-transcribe-web` (Local Web UI on `http://127.0.0.1:8010`)

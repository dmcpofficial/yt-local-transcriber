# yt-local-transcriber

100% **local AI** YouTube MP3 downloader and multilingual/Sinhala (`සිංහල`) transcriber with both a **1-click Local Web UI** and a **CLI**. Runs completely offline on NVIDIA CUDA (VGA) or CPU after model download — **no Gemini, OpenAI, or cloud API keys required**.

## Features
- **Single link, batch link list, or YouTube playlist** → converts to 192kbps `.mp3` via `yt-dlp` + `ffmpeg`
- **Sinhala (`si`) & Multilingual Auto-detect** powered by `faster-whisper` (`large-v3-turbo`, `large-v3`, `medium`, `small`, `base`) + optional fine-tuned Sinhala Transformers model
- **Preserves UTF-8 & Sinhala ZWJ (`\u200d`, e.g. `ශ්‍රී`, `ක්‍ර`)** across `.txt`, `.plain.txt`, `.srt`, and `.json`
- **Local Auto Web UI** (`http://127.0.0.1:8010`) with live queue progress, inline MP3 player, transcript viewer + copy, and ZIP export
- **6 GB VRAM friendly** (defaults to `int8` + `vad_filter=True`, loads model once per batch, automatic CPU fallback)

## Quick Start

### Prerequisites
- Python 3.11+
- `ffmpeg` on `PATH`
- `uv` (`pip install uv`)

### Setup
```powershell
uv sync --extra dev
uv run pytest
```

### Run Local Web UI
Double-click `Launch_Web.bat` or run:
```powershell
uv run yt-transcribe-web
```
Then open `http://127.0.0.1:8010`, paste a YouTube link or link batch, and click **Start Auto MP3 Download & Transcribe**.

### Run CLI
```powershell
# Single link (auto-detect language)
uv run yt-transcribe "https://www.youtube.com/watch?v=VIDEO_ID"

# Batch links / playlists from links.txt (force Sinhala, all formats)
uv run yt-transcribe -f links.txt -l si -m large-v3 --formats txt,plain,srt,json

# Optional fine-tuned Sinhala model
uv sync --extra sinhala
uv run yt-transcribe -f links.txt --sinhala-model
```

<p align="center">
  <img src="src/yt_transcriber/logo.svg" alt="LankaScribe Logo" width="84" height="84" />
</p>

# 🇱🇰 LankaScribe — Local Sinhala (සිංහල) & Multilingual YouTube MP3 Transcriber

A **100% local, offline AI** YouTube MP3 downloader and transcriber built with a strong focus on **Sinhala (`සිංහල`)** audio, while also supporting English, Tamil, Hindi, and multilingual auto-detection.

Paste a single YouTube link, a batch of links, or a playlist into the **Local Auto Web UI** (or CLI) — it automatically downloads every video as `.mp3` and generates accurate Sinhala Unicode transcripts on your own **NVIDIA VGA (CUDA)** or **CPU**. **No Gemini, OpenAI, or cloud API keys required.**

---

## ✨ Why It's Built for Sinhala (`සිංහල`)
- **Native Sinhala Unicode & ZWJ Preservation**: Keeps Zero-Width Joiners (`\u200d`) intact so Sinhala conjuncts like `ශ්‍රී`, `ක්‍ර`, and `ලංකාව` render properly across `.txt`, `.plain.txt`, `.srt`, and `.json` (`ensure_ascii=False`).
- **Dual Local Sinhala AI Engines**:
  1. **Multilingual `faster-whisper`** (`large-v3-turbo` / `large-v3`) — fast on 6 GB VRAM GPUs (e.g., GTX 1060) with `int8` + VAD filtering, great for Sinhala and Sinhala/English mixed speech.
  2. **Optional Fine-Tuned Sinhala Model** (`SinhaSpeech/whisper-small-sinhala-run12-best`) — dedicated local Sinhala ASR model via Hugging Face Transformers (`uv sync --extra sinhala`).
- **Sinhala-Ready Web UI**: Styled with `Noto Sans Sinhala` so Sinhala transcripts are crisp and easy to read, copy, or export.
- **100% Local & Free**: Runs completely offline after the one-time model download — zero API quotas, zero subscription costs, full privacy.

---

## 🚀 Key Features
- **1-Click Auto Web UI (`http://127.0.0.1:8010`)**: Paste one YouTube link, a multi-line link batch, or a playlist → automatically downloads MP3s and transcribes everything in sequence.
- **Multiple Output Formats**: Saves `.txt` (timestamped), `.plain.txt` (clean text), `.srt` (subtitles for CapCut / Premiere / YouTube), and `.json` (UTF-8 structured data) immediately after each file finishes.
- **Built-in Audio Player & ZIP Export**: Play downloaded MP3s, view/copy transcripts in-browser, open `downloads/` or `transcripts/` folders, or export all transcripts as a ZIP.
- **Smart Hardware Handling**: Automatically uses NVIDIA CUDA (VGA) when available and falls back safely to CPU. Loads the AI model once per batch to save VRAM and time.

---

## 🛠️ Prerequisites
- **Python 3.11+**
- **FFmpeg** on `PATH` (for converting YouTube audio to 192kbps `.mp3`)
- **`uv`** (`pip install uv`)

---

## ⚡ Quick Start

### 1. Install Dependencies
```powershell
uv sync --extra dev
uv run pytest
```

### 2. Launch the Local Auto Web UI (Recommended)
Double-click **`Launch_Web.bat`** or run:
```powershell
uv run yt-transcribe-web
```
Open **`http://127.0.0.1:8010`**, paste your YouTube link or link batch, choose **Auto Language** or **Force Sinhala (`සිංහල`)**, and click **Start Auto MP3 Download & Transcribe**.

---

## 💻 CLI Usage

```powershell
# Single YouTube video in Sinhala (using large-v3-turbo on VGA/CPU)
uv run yt-transcribe "https://www.youtube.com/watch?v=VIDEO_ID" -l si

# Batch links or playlists from links.txt (Force Sinhala, highest accuracy, all formats)
uv run yt-transcribe -f links.txt -l si -m large-v3 --formats txt,plain,srt,json

# Auto-detect language (Sinhala / English / Tamil / Hindi / etc.)
uv run yt-transcribe "https://www.youtube.com/watch?v=VIDEO_ID"

# Force CPU mode (if you don't want to use VGA/GPU)
uv run yt-transcribe -f links.txt -l si --device cpu
```

### Optional: Fine-Tuned Sinhala Model (`SinhaSpeech`)
```powershell
uv sync --extra sinhala
uv run yt-transcribe -f links.txt --sinhala-model
```
*(You can also enable **Use Sinhala Fine-tuned model** inside Advanced Local AI Settings in the Web UI once installed.)*

---

## 📂 Project Structure
```text
yt-local-transcriber/
├── AGENTS.md                        # Local-only AI & Sinhala UTF-8 project rules
├── Launch_Web.bat                   # 1-click Windows launcher for the Web UI
├── pyproject.toml                   # Project & uv dependency config
├── links.txt                        # Batch YouTube URLs (one per line)
├── src/yt_transcriber/
│   ├── web.py                       # FastAPI local web server & batch worker
│   ├── web_ui.html                  # Dark studio Web UI with Noto Sans Sinhala
│   ├── cli.py                       # Command-line interface
│   ├── downloader.py                # yt-dlp + FFmpeg MP3 downloader
│   ├── formatters.py                # UTF-8 / ZWJ-safe TXT, PLAIN, SRT, JSON writers
│   ├── config.py                    # Default paths & Sinhala/Whisper model settings
│   ├── models.py                    # Transcript & segment data models
│   └── backends/
│       ├── whisper_backend.py       # Local faster-whisper (CUDA VGA / CPU)
│       └── sinhala_backend.py       # Optional fine-tuned Sinhala Transformers model
├── tests/
│   └── test_core.py                 # Offline unit tests (including Sinhala ZWJ checks)
├── downloads/                       # Downloaded MP3 files (gitignored)
└── transcripts/                     # Generated transcripts (gitignored)
```

---

## ✅ Running Tests
Tests run 100% offline without GPU, internet, or FFmpeg:
```powershell
uv run pytest
```

---

## 💡 Hardware Notes
- **`large-v3-turbo` (`int8`)**: ~1.5–2 GB VRAM — fast and accurate for Sinhala + English on a 6 GB GPU (like GTX 1060).
- **`large-v3` (`int8`)**: ~3–4 GB VRAM — highest Whisper accuracy for pure Sinhala audio.
- If `yt-dlp` ever flags YouTube JS signature extraction, install **Deno** or **Node.js** on `PATH`.

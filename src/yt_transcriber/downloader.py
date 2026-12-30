import logging
import os
import shutil
from collections.abc import Callable
from pathlib import Path

import yt_dlp

from yt_transcriber.config import ARCHIVE_FILENAME

logger = logging.getLogger(__name__)

LogCallback = Callable[[str, str], None]


def load_urls(cli_urls: list[str], file_path: Path | None) -> list[str]:
    urls = list(cli_urls)
    if file_path is not None:
        for line in file_path.read_text(encoding="utf-8").splitlines():
            clean = line.strip()
            if clean and not clean.startswith("#"):
                urls.append(clean)
    return list(dict.fromkeys(urls))


def ensure_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "FFmpeg not found on PATH. Install FFmpeg and restart your terminal."
        )


def find_js_runtime() -> tuple[str, str] | None:
    """Locate Deno or Node.js on PATH or common Windows install locations for yt-dlp."""
    candidates: list[tuple[str, str | None]] = [
        ("deno", shutil.which("deno")),
        ("deno", str(Path.home() / ".deno" / "bin" / "deno.exe")),
        ("deno", str(Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "deno.exe")),
        ("node", shutil.which("node")),
        ("node", r"C:\Program Files\nodejs\node.exe"),
        ("node", r"c:\Users\dmcpc\Desktop\Clipping Project\clip_factory\.venv\Lib\site-packages\playwright\driver\node.exe"),
    ]
    for name, path_str in candidates:
        if path_str and Path(path_str).is_file():
            return name, path_str
    return None


def _find_mp3(info: dict, ydl: yt_dlp.YoutubeDL, download_dir: Path) -> Path | None:
    candidate = Path(ydl.prepare_filename(info)).with_suffix(".mp3")
    if candidate.exists():
        return candidate
    vid_id = info.get("id")
    if vid_id:
        matches = list(download_dir.glob(f"* [{vid_id}].mp3"))
        if matches:
            return matches[0]
    return None


def _collect_mp3s(
    info: dict | None,
    ydl: yt_dlp.YoutubeDL,
    download_dir: Path,
    found: list[Path],
) -> None:
    if not info:
        return
    if "entries" in info:
        for entry in info["entries"] or []:
            _collect_mp3s(entry, ydl, download_dir, found)
        return
    mp3_path = _find_mp3(info, ydl, download_dir)
    if mp3_path and mp3_path not in found:
        found.append(mp3_path)


class _YtdlpLogger:
    def __init__(self, on_log: LogCallback | None, errors: list[str]) -> None:
        self._on_log = on_log
        self._errors = errors

    def debug(self, msg: str) -> None:
        text = (msg or "").strip()
        if not text:
            return
        # Only forward high-signal yt-dlp lines (skip verbose debug spam)
        if text.startswith(("[youtube]", "[download]", "[ExtractAudio]", "[info]")):
            if "[download]" in text and "%" in text:
                return  # Progress hook handles download percentages cleanly
            if self._on_log:
                self._on_log("INFO", text)

    def warning(self, msg: str) -> None:
        text = (msg or "").strip()
        if text and self._on_log:
            self._on_log("WARN", text)

    def error(self, msg: str) -> None:
        text = (msg or "").strip()
        if text:
            self._errors.append(text)
            if self._on_log:
                self._on_log("ERROR", text)


def download_mp3s(
    urls: list[str],
    download_dir: Path,
    force: bool = False,
    on_log: LogCallback | None = None,
    errors_out: list[str] | None = None,
) -> list[Path]:
    ensure_ffmpeg()
    download_dir.mkdir(parents=True, exist_ok=True)

    captured_errors: list[str] = errors_out if errors_out is not None else []
    js_rt = find_js_runtime()
    if js_rt and on_log:
        on_log("INFO", f"JS runtime detected for yt-dlp: {js_rt[0]} ({js_rt[1]})")
    elif not js_rt and on_log:
        on_log("WARN", "No Deno/Node.js runtime found — using mobile client fallback for YouTube.")

    last_pct = {"val": -10}

    def _progress_hook(d: dict) -> None:
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            if total > 0:
                pct = int((done / total) * 100)
                if pct >= last_pct["val"] + 20 or pct == 100:
                    last_pct["val"] = pct
                    if on_log:
                        on_log(
                            "INFO",
                            f"Downloading audio: {pct}% ({done / 1_048_576:.1f} / {total / 1_048_576:.1f} MB)",
                        )
        elif status == "finished":
            last_pct["val"] = -10
            if on_log:
                on_log("INFO", "Audio downloaded — converting to 192kbps MP3 with FFmpeg...")

    base_opts: dict = {
        "format": "bestaudio/best",
        "outtmpl": str(download_dir / "%(title).80s [%(id)s].%(ext)s"),
        "windowsfilenames": True,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ],
        "noplaylist": False,
        "ignoreerrors": True,
        "retries": 3,
        "fragment_retries": 3,
        "progress_hooks": [_progress_hook],
        "logger": _YtdlpLogger(on_log, captured_errors),
    }
    if not force:
        base_opts["download_archive"] = str(download_dir / ARCHIVE_FILENAME)
    if js_rt:
        base_opts["js_runtimes"] = {js_rt[0]: {"path": js_rt[1]}}

    mp3_files: list[Path] = []
    for idx, url in enumerate(urls, start=1):
        logger.info("Downloading (%d/%d): %s", idx, len(urls), url)
        if on_log:
            on_log("INFO", f"[{idx}/{len(urls)}] Starting download: {url}")

        before_count = len(mp3_files)
        err_start = len(captured_errors)

        with yt_dlp.YoutubeDL(base_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            _collect_mp3s(info, ydl, download_dir, mp3_files)

        # If first attempt hit 403 Forbidden and produced nothing, retry with Android/TV client
        new_errors = captured_errors[err_start:]
        if len(mp3_files) == before_count and any("403" in e for e in new_errors):
            if on_log:
                on_log("WARN", f"[{idx}/{len(urls)}] HTTP 403 detected — retrying with Android/TV client...")
            retry_opts = {
                **base_opts,
                "extractor_args": {"youtube": {"player_client": ["android", "tv", "web"]}},
            }
            with yt_dlp.YoutubeDL(retry_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                _collect_mp3s(info, ydl, download_dir, mp3_files)

        if len(mp3_files) > before_count and on_log:
            on_log("INFO", f"[{idx}/{len(urls)}] MP3 ready: {mp3_files[-1].name}")

    return mp3_files

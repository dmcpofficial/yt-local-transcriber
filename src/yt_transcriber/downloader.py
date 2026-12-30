import logging
import shutil
from pathlib import Path

import yt_dlp

from yt_transcriber.config import ARCHIVE_FILENAME

logger = logging.getLogger(__name__)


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


def download_mp3s(
    urls: list[str],
    download_dir: Path,
    force: bool = False,
) -> list[Path]:
    ensure_ffmpeg()
    download_dir.mkdir(parents=True, exist_ok=True)

    ydl_opts: dict = {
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
    }
    if not force:
        ydl_opts["download_archive"] = str(download_dir / ARCHIVE_FILENAME)

    mp3_files: list[Path] = []
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        for url in urls:
            logger.info("Downloading: %s", url)
            info = ydl.extract_info(url, download=True)
            _collect_mp3s(info, ydl, download_dir, mp3_files)
    return mp3_files

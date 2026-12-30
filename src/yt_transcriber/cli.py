import argparse
import logging
import sys
from pathlib import Path

from yt_transcriber.config import (
    DEFAULT_FORMATS,
    DEFAULT_SINHALA_MODEL,
    DEFAULT_WHISPER_MODEL,
    DOWNLOAD_DIR,
    TRANSCRIPT_DIR,
)
from yt_transcriber.downloader import download_mp3s, load_urls
from yt_transcriber.formatters import output_path_for, parse_formats, save_transcript

logger = logging.getLogger(__name__)


def _setup_utf8_console() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Local YouTube MP3 downloader & multilingual/Sinhala transcriber."
    )
    parser.add_argument("urls", nargs="*", help="YouTube video or playlist URL(s).")
    parser.add_argument("-f", "--file", type=Path, help="Text file with one URL per line.")
    parser.add_argument("-l", "--lang", default=None, help="Language code (e.g. si, en, ta).")
    parser.add_argument("-m", "--model", default=DEFAULT_WHISPER_MODEL, help="Whisper model size.")
    parser.add_argument(
        "--sinhala-model",
        action="store_true",
        help=f"Use fine-tuned Sinhala model ({DEFAULT_SINHALA_MODEL}).",
    )
    parser.add_argument("--device", default="auto", choices=("auto", "cuda", "cpu"))
    parser.add_argument("--compute-type", default="int8", help="e.g. int8, float32.")
    parser.add_argument(
        "--formats",
        default=",".join(DEFAULT_FORMATS),
        help="Comma-separated outputs: txt,plain,srt,json",
    )
    parser.add_argument("--download-dir", type=Path, default=DOWNLOAD_DIR)
    parser.add_argument("--out-dir", type=Path, default=TRANSCRIPT_DIR)
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Transcribe existing MP3 files inside --download-dir.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download archived videos and overwrite existing transcripts.",
    )
    return parser


def main() -> None:
    _setup_utf8_console()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    parser = _build_parser()
    args = parser.parse_args()
    formats = parse_formats(args.formats)

    if args.skip_download:
        mp3_files = sorted(args.download_dir.glob("*.mp3"))
    else:
        urls = load_urls(args.urls, args.file)
        if not urls:
            parser.error("Provide URL(s), -f links.txt, or --skip-download.")
        mp3_files = download_mp3s(urls, args.download_dir, force=args.force)

    if not mp3_files:
        logger.warning(
            "No MP3 files queued. If videos were already archived, run with --skip-download or --force."
        )
        return

    pending: list[Path] = []
    skipped = 0
    for mp3 in mp3_files:
        if not args.force and all(
            output_path_for(args.out_dir, mp3.stem, fmt).exists() for fmt in formats
        ):
            logger.info("Skipping existing transcript: %s", mp3.name)
            skipped += 1
        else:
            pending.append(mp3)

    if not pending:
        logger.info("All %d file(s) already transcribed.", skipped)
        return

    if args.sinhala_model:
        from yt_transcriber.backends.sinhala_backend import SinhalaWhisperBackend

        backend = SinhalaWhisperBackend(DEFAULT_SINHALA_MODEL)
    else:
        from yt_transcriber.backends.whisper_backend import WhisperBackend

        backend = WhisperBackend(args.model, device=args.device, compute_type=args.compute_type)

    done = 0
    for mp3 in pending:
        logger.info("Transcribing: %s", mp3.name)
        result = backend.transcribe(mp3, language=args.lang)
        save_transcript(result, args.out_dir, formats)
        done += 1
        logger.info("Saved %s transcript(s) for: %s", ",".join(formats), mp3.stem)

    logger.info("Done! Transcribed: %d | Skipped: %d", done, skipped)


if __name__ == "__main__":
    main()

import json
from collections.abc import Sequence
from pathlib import Path

from yt_transcriber.config import SUPPORTED_FORMATS
from yt_transcriber.models import TranscriptResult


def format_timestamp_txt(seconds: float) -> str:
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    hrs, mins = divmod(mins, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs else f"{mins:02d}:{secs:02d}"


def format_timestamp_srt(seconds: float) -> str:
    total_ms = int(round(max(0.0, seconds) * 1000))
    hrs, rem = divmod(total_ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def output_path_for(output_dir: Path, stem: str, fmt: str) -> Path:
    suffix = ".plain.txt" if fmt == "plain" else f".{fmt}"
    return output_dir / f"{stem}{suffix}"


def parse_formats(raw: str) -> list[str]:
    selected = [item.strip().lower() for item in raw.split(",") if item.strip()]
    invalid = [item for item in selected if item not in SUPPORTED_FORMATS]
    if invalid:
        raise ValueError(
            f"Unsupported format(s): {', '.join(invalid)}. "
            f"Choose from: {', '.join(SUPPORTED_FORMATS)}"
        )
    return list(dict.fromkeys(selected))


def save_transcript(
    result: TranscriptResult,
    output_dir: Path,
    formats: Sequence[str],
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    stem = result.audio_path.stem

    for fmt in formats:
        path = output_path_for(output_dir, stem, fmt)
        if fmt == "txt":
            header = (
                f"Language: {result.language} ({result.language_probability:.0%})\n"
                f"Backend: {result.backend} ({result.model_name})\n\n"
            )
            lines = [f"[{format_timestamp_txt(s.start)}] {s.text}" for s in result.segments]
            content = header + "\n".join(lines) + "\n"
        elif fmt == "plain":
            content = result.full_text + "\n"
        elif fmt == "srt":
            blocks = [
                f"{idx}\n{format_timestamp_srt(s.start)} --> {format_timestamp_srt(s.end)}\n{s.text}"
                for idx, s in enumerate(result.segments, start=1)
            ]
            content = "\n\n".join(blocks) + ("\n" if blocks else "")
        elif fmt == "json":
            payload = {
                "audio_file": result.audio_path.name,
                "language": result.language,
                "language_probability": result.language_probability,
                "backend": result.backend,
                "model_name": result.model_name,
                "text": result.full_text,
                "segments": [
                    {"start": s.start, "end": s.end, "text": s.text}
                    for s in result.segments
                ],
            }
            content = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        else:
            continue

        path.write_text(content, encoding="utf-8")
        saved.append(path)
    return saved

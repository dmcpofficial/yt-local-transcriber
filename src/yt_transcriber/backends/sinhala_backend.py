import logging
from pathlib import Path

from yt_transcriber.models import Segment, TranscriptResult

logger = logging.getLogger(__name__)


class SinhalaWhisperBackend:
    """Optional fine-tuned local Sinhala model via Hugging Face Transformers."""

    def __init__(self, model_name: str) -> None:
        import torch
        from transformers import pipeline

        self.model_name = model_name
        device = 0 if torch.cuda.is_available() else -1
        logger.info("Loading Sinhala model '%s' (device=%s)...", model_name, device)
        self._asr = pipeline(
            "automatic-speech-recognition",
            model=model_name,
            chunk_length_s=30,
            device=device,
        )

    def transcribe(
        self, mp3_path: Path, language: str | None = None
    ) -> TranscriptResult:
        _ = language
        res = self._asr(
            str(mp3_path),
            return_timestamps=True,
            generate_kwargs={"language": "sinhala", "task": "transcribe"},
        )
        segments: list[Segment] = []
        for chunk in res.get("chunks") or []:
            text = (chunk.get("text") or "").strip()
            if not text:
                continue
            ts = chunk.get("timestamp") or (0.0, 0.0)
            start = float(ts[0]) if ts[0] is not None else 0.0
            end = float(ts[1]) if ts[1] is not None else start
            segments.append(Segment(start=start, end=end, text=text))

        if not segments and (res.get("text") or "").strip():
            segments.append(Segment(start=0.0, end=0.0, text=res["text"].strip()))

        return TranscriptResult(
            audio_path=mp3_path,
            language="si",
            language_probability=1.0,
            backend="transformers-sinhala",
            model_name=self.model_name,
            segments=segments,
        )

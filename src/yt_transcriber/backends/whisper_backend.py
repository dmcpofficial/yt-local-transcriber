import ctypes
import logging
import os
import site
import sys
from collections.abc import Callable
from pathlib import Path

from yt_transcriber.models import Segment, TranscriptResult

# Prevent Windows HuggingFace Hub Xet hangs & symlink warnings
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

logger = logging.getLogger(__name__)


def _register_nvidia_dlls() -> None:
    """Register CUDA 12 runtime DLL folders on Windows if installed locally or in Clip Factory."""
    if sys.platform != "win32":
        return
    roots: list[Path] = [Path(sys.prefix) / "Lib" / "site-packages"]
    for sp in site.getsitepackages():
        p = Path(sp)
        if p not in roots:
            roots.append(p)
    # Reuse CUDA DLLs from sibling Clipping Project venv if present (avoids 500MB duplicate install)
    clip_sp = Path(r"c:\Users\dmcpc\Desktop\Clipping Project\clip_factory\.venv\Lib\site-packages")
    if clip_sp.is_dir() and clip_sp not in roots:
        roots.append(clip_sp)

    added: list[str] = []
    for root in roots:
        nv_root = root / "nvidia"
        if not nv_root.is_dir():
            continue
        for sub in ("cublas", "cudnn", "cuda_runtime"):
            bin_dir = nv_root / sub / "bin"
            if bin_dir.is_dir():
                bin_str = str(bin_dir)
                if hasattr(os, "add_dll_directory"):
                    try:
                        os.add_dll_directory(bin_str)
                    except OSError:
                        pass
                if bin_str not in os.environ.get("PATH", ""):
                    added.append(bin_str)
    if added:
        os.environ["PATH"] = ";".join(added) + ";" + os.environ.get("PATH", "")


_register_nvidia_dlls()


def cuda_available() -> bool:
    """Return True if ctranslate2 detects a CUDA GPU and cublas64_12 is loadable."""
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() <= 0:
            return False
        if sys.platform == "win32":
            ctypes.WinDLL("cublas64_12.dll")
        return True
    except Exception:
        return False


class WhisperBackend:
    """Multilingual local transcription using faster-whisper (supports Sinhala `si`)."""

    def __init__(
        self,
        model_name: str,
        device: str = "auto",
        compute_type: str = "int8",
    ) -> None:
        from faster_whisper import WhisperModel

        self.model_name = model_name
        resolved_device = "cuda" if (device in ("auto", "cuda") and cuda_available()) else "cpu"
        resolved_compute = compute_type if resolved_device == "cuda" else "int8"
        self.device = resolved_device
        logger.info(
            "Loading faster-whisper '%s' (device=%s, compute=%s)...",
            model_name,
            resolved_device,
            resolved_compute,
        )
        try:
            self._model = WhisperModel(model_name, device=resolved_device, compute_type=resolved_compute)
        except Exception:
            logger.warning("CUDA init failed for '%s'; falling back to CPU int8.", model_name)
            self.device = "cpu"
            self._model = WhisperModel(model_name, device="cpu", compute_type="int8")

    def transcribe(
        self,
        mp3_path: Path,
        language: str | None = None,
        on_log: Callable[[str, str], None] | None = None,
    ) -> TranscriptResult:
        raw_segments, info = self._model.transcribe(
            str(mp3_path),
            language=language,
            vad_filter=True,
            beam_size=5,
        )
        total_dur = float(getattr(info, "duration", 0.0) or 0.0)
        if on_log:
            on_log(
                "INFO",
                f"Detected language: {info.language} ({info.language_probability:.0%}) · Duration: {int(total_dur // 60)}:{int(total_dur % 60):02d}",
            )

        segments: list[Segment] = []
        last_pct = -20
        for s in raw_segments:
            text = s.text.strip()
            if text:
                segments.append(Segment(start=float(s.start), end=float(s.end), text=text))
            if total_dur > 0 and on_log:
                pct = int(min(100, (float(s.end) / total_dur) * 100))
                if pct >= last_pct + 20 or pct == 100:
                    last_pct = pct
                    on_log(
                        "INFO",
                        f"[{self.device.upper()}] Transcribed {pct}% ({int(s.end // 60)}:{int(s.end % 60):02d} / {int(total_dur // 60)}:{int(total_dur % 60):02d})",
                    )

        return TranscriptResult(
            audio_path=mp3_path,
            language=info.language,
            language_probability=float(info.language_probability),
            backend=f"faster-whisper ({self.device.upper()})",
            model_name=self.model_name,
            segments=segments,
        )

from __future__ import annotations

import asyncio
import io
import os
import re
import shutil
import zipfile
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel

from yt_transcriber.backends.whisper_backend import WhisperBackend, cuda_available
from yt_transcriber.config import (
    DEFAULT_SINHALA_MODEL,
    DEFAULT_WHISPER_MODEL,
    DOWNLOAD_DIR,
    TRANSCRIPT_DIR,
)
from yt_transcriber.downloader import download_mp3s, find_js_runtime
from yt_transcriber.formatters import output_path_for, parse_formats, save_transcript


URL_RE = re.compile(r"https?://[^\s,;'\"<>()]+", re.IGNORECASE)
UI_HTML_PATH = Path(__file__).resolve().parent / "web_ui.html"
LOGO_SVG_PATH = Path(__file__).resolve().parent / "logo.svg"


@dataclass
class BatchJob:
    id: int
    urls: list[str]
    language: str | None
    device: str
    model: str
    use_sinhala_model: bool
    formats: list[str]
    force: bool = False
    status: str = "queued"  # queued | downloading | transcribing | done | failed
    progress: float = 0.0
    message: str = "Queued"
    error: str = ""
    items: list[dict[str, Any]] = field(default_factory=list)


class JobManager:
    def __init__(self) -> None:
        self.jobs: list[BatchJob] = []
        self.logs: deque[dict[str, str]] = deque(maxlen=400)
        self._next_id = 1
        self._queue: asyncio.Queue[int] = asyncio.Queue()
        self._backend_cache: dict[tuple[str, str, bool], Any] = {}
        self._worker_task: asyncio.Task[None] | None = None

    def log(self, level: str, message: str) -> None:
        self.logs.append(
            {
                "ts": datetime.now().strftime("%H:%M:%S"),
                "level": level.upper(),
                "message": str(message),
            }
        )

    def clear_logs(self) -> None:
        self.logs.clear()

    def start(self) -> None:
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._worker_loop())
            js_rt = find_js_runtime()
            self.log(
                "INFO",
                f"Server ready · CUDA={'ON' if cuda_available() else 'OFF'} · FFmpeg={'OK' if shutil.which('ffmpeg') else 'MISSING'} · JS Runtime={js_rt[0] if js_rt else 'NONE'}",
            )

    async def stop(self) -> None:
        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass

    def enqueue(self, req: EnqueueRequest) -> BatchJob:
        urls = list(dict.fromkeys(u.rstrip(".,;)") for u in URL_RE.findall(req.links_text or "")))
        if not urls and not req.skip_download:
            raise HTTPException(status_code=400, detail="Paste at least one valid YouTube URL.")
        formats = parse_formats(req.formats or "txt,plain,srt,json")
        lang = (req.language or "").strip().lower() or None
        if lang == "auto":
            lang = None

        job = BatchJob(
            id=self._next_id,
            urls=urls,
            language=lang,
            device=req.device if req.device in ("auto", "cuda", "cpu") else "auto",
            model=(req.model or DEFAULT_WHISPER_MODEL).strip(),
            use_sinhala_model=bool(req.use_sinhala_model),
            formats=formats,
            force=bool(req.force),
        )
        self._next_id += 1
        self.jobs.insert(0, job)
        self.log(
            "INFO",
            f"Batch #{job.id} queued: {len(urls)} link(s) · lang={lang or 'auto'} · model={DEFAULT_SINHALA_MODEL if job.use_sinhala_model else job.model} · device={job.device}",
        )
        self._queue.put_nowait(job.id)
        return job

    def get_job(self, job_id: int) -> BatchJob | None:
        for j in self.jobs:
            if j.id == job_id:
                return j
        return None

    def _get_backend(self, job: BatchJob) -> Any:
        key = (job.model, job.device, job.use_sinhala_model)
        if key not in self._backend_cache:
            # Keep only one loaded model in VRAM at a time (safe for 6GB GPU)
            self._backend_cache.clear()
            model_label = DEFAULT_SINHALA_MODEL if job.use_sinhala_model else job.model
            self.log("INFO", f"Loading local AI model '{model_label}' (first run downloads model once)...")
            if job.use_sinhala_model:
                from yt_transcriber.backends.sinhala_backend import SinhalaWhisperBackend

                self._backend_cache[key] = SinhalaWhisperBackend(DEFAULT_SINHALA_MODEL)
            else:
                self._backend_cache[key] = WhisperBackend(
                    job.model, device=job.device, compute_type="int8"
                )
            self.log("INFO", f"Model '{model_label}' loaded and ready.")
        return self._backend_cache[key]

    async def _worker_loop(self) -> None:
        while True:
            job_id = await self._queue.get()
            job = self.get_job(job_id)
            if job is None:
                continue
            try:
                await asyncio.to_thread(self._run_job_sync, job)
            except Exception as exc:
                job.status = "failed"
                job.message = "Failed"
                job.error = str(exc)
                self.log("ERROR", f"Batch #{job.id} failed: {exc}")

    def _run_job_sync(self, job: BatchJob) -> None:
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)

        dl_errors: list[str] = []
        if job.urls:
            job.status = "downloading"
            job.progress = 8.0
            job.message = f"Downloading MP3 for {len(job.urls)} link(s)..."
            mp3_files = download_mp3s(
                job.urls,
                DOWNLOAD_DIR,
                force=job.force,
                on_log=self.log,
                errors_out=dl_errors,
            )
        else:
            mp3_files = sorted(DOWNLOAD_DIR.glob("*.mp3"))

        if not mp3_files:
            if dl_errors:
                job.status = "failed"
                job.progress = 0.0
                job.message = f"Download failed for all {len(job.urls)} link(s)."
                job.error = dl_errors[-1]
                self.log("ERROR", f"Batch #{job.id}: 0 MP3s downloaded. Last error: {dl_errors[-1]}")
            else:
                job.status = "done"
                job.progress = 100.0
                job.message = "No new MP3s queued (already in archive — enable Force to re-run)."
                self.log("WARN", f"Batch #{job.id}: all links were already in download archive.")
            return

        job.status = "transcribing"
        job.progress = 30.0
        job.message = f"Loading local AI model ({DEFAULT_SINHALA_MODEL if job.use_sinhala_model else job.model})..."
        backend = self._get_backend(job)

        total = len(mp3_files)
        for idx, mp3 in enumerate(mp3_files, start=1):
            job.message = f"Transcribing {idx}/{total}: {mp3.name}"
            job.progress = round(30.0 + ((idx - 1) / total) * 68.0, 1)
            self.log("INFO", f"[{idx}/{total}] Transcribing: {mp3.name}")

            already_done = not job.force and all(
                output_path_for(TRANSCRIPT_DIR, mp3.stem, fmt).exists() for fmt in job.formats
            )
            if not already_done:
                if isinstance(backend, WhisperBackend):
                    result = backend.transcribe(mp3, language=job.language, on_log=self.log)
                else:
                    result = backend.transcribe(mp3, language=job.language)
                # Save immediately after each file so interrupted batches keep progress
                save_transcript(result, TRANSCRIPT_DIR, job.formats)
                self.log(
                    "INFO",
                    f"[{idx}/{total}] Saved {', '.join(job.formats)} for: {mp3.stem} ({len(result.segments)} segments)",
                )
                preview = result.full_text[:500] + ("..." if len(result.full_text) > 500 else "")
                det_lang = result.language
            else:
                self.log("INFO", f"[{idx}/{total}] Skipped (transcript already exists): {mp3.stem}")
                txt_p = output_path_for(TRANSCRIPT_DIR, mp3.stem, "plain")
                if not txt_p.exists():
                    txt_p = output_path_for(TRANSCRIPT_DIR, mp3.stem, "txt")
                text_val = txt_p.read_text(encoding="utf-8") if txt_p.exists() else ""
                preview = text_val[:500] + ("..." if len(text_val) > 500 else "")
                det_lang = job.language or "cached"

            job.items.append(
                {
                    "stem": mp3.stem,
                    "mp3_name": mp3.name,
                    "language": det_lang,
                    "preview": preview,
                    "formats": [
                        fmt for fmt in job.formats if output_path_for(TRANSCRIPT_DIR, mp3.stem, fmt).exists()
                    ],
                }
            )
            job.progress = round(30.0 + (idx / total) * 68.0, 1)

        job.status = "done"
        job.progress = 100.0
        job.message = f"Completed {total} file(s)."
        if dl_errors:
            job.error = f"{len(dl_errors)} download warning/error(s) occurred (see Activity Log)."
        self.log("INFO", f"Batch #{job.id} finished: {total} file(s) ready.")


class EnqueueRequest(BaseModel):
    links_text: str = ""
    language: str = "auto"
    device: str = "auto"
    model: str = DEFAULT_WHISPER_MODEL
    use_sinhala_model: bool = False
    formats: str = "txt,plain,srt,json"
    force: bool = False
    skip_download: bool = False


manager = JobManager()


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        manager.start()
        try:
            yield
        finally:
            await manager.stop()

    app = FastAPI(title="LankaScribe — Local Sinhala & Multilingual AI Transcriber", version="0.1.0", lifespan=lifespan)

    @app.get("/", response_class=HTMLResponse)
    async def home() -> HTMLResponse:
        return HTMLResponse(UI_HTML_PATH.read_text(encoding="utf-8"))

    @app.get("/favicon.svg")
    async def favicon_svg():
        return FileResponse(path=str(LOGO_SVG_PATH), media_type="image/svg+xml")

    @app.get("/api/status")
    async def api_status() -> dict[str, Any]:
        js_rt = find_js_runtime()
        return {
            "ok": True,
            "cuda": cuda_available(),
            "ffmpeg": shutil.which("ffmpeg") is not None,
            "js_runtime": js_rt[0] if js_rt else None,
            "default_model": DEFAULT_WHISPER_MODEL,
            "sinhala_model": DEFAULT_SINHALA_MODEL,
        }

    @app.get("/api/jobs")
    async def api_jobs() -> dict[str, Any]:
        return {"jobs": [asdict(j) for j in manager.jobs]}

    @app.get("/api/logs")
    async def api_logs() -> dict[str, Any]:
        return {"logs": list(manager.logs)}

    @app.post("/api/logs/clear")
    async def api_clear_logs() -> dict[str, bool]:
        manager.clear_logs()
        return {"ok": True}

    @app.post("/api/jobs")
    async def api_enqueue(req: EnqueueRequest) -> dict[str, Any]:
        try:
            job = manager.enqueue(req)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"job": asdict(job)}

    @app.get("/api/library")
    async def api_library() -> dict[str, Any]:
        """List all saved MP3s and transcripts on disk (survives restarts)."""
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
        stems: dict[str, dict[str, Any]] = {}
        for mp3 in sorted(DOWNLOAD_DIR.glob("*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True):
            stems[mp3.stem] = {
                "stem": mp3.stem,
                "mp3": True,
                "mp3_size_mb": round(mp3.stat().st_size / 1_048_576, 1),
                "formats": [],
            }
        for fmt in ("txt", "plain", "srt", "json"):
            for p in TRANSCRIPT_DIR.iterdir():
                if not p.is_file():
                    continue
                if fmt == "plain" and p.name.endswith(".plain.txt"):
                    stem = p.name[: -len(".plain.txt")]
                elif fmt != "plain" and p.suffix == f".{fmt}" and not p.name.endswith(".plain.txt"):
                    stem = p.stem
                else:
                    continue
                entry = stems.setdefault(stem, {"stem": stem, "mp3": False, "mp3_size_mb": 0.0, "formats": []})
                if fmt not in entry["formats"]:
                    entry["formats"].append(fmt)
        for item in stems.values():
            preview_path = output_path_for(TRANSCRIPT_DIR, item["stem"], "plain")
            if not preview_path.is_file():
                preview_path = output_path_for(TRANSCRIPT_DIR, item["stem"], "txt")
            if preview_path.is_file():
                txt = preview_path.read_text(encoding="utf-8").strip()
                item["preview"] = txt[:400] + ("..." if len(txt) > 400 else "")
            else:
                item["preview"] = ""
        return {"items": list(stems.values())}

    def _safe_stem(stem: str) -> str:
        if "/" in stem or "\\" in stem or ".." in stem:
            raise HTTPException(status_code=400, detail="Invalid filename")
        return stem

    @app.get("/api/file/{kind}/{stem}")
    async def api_download_file(kind: str, stem: str):
        safe = _safe_stem(stem)
        if kind == "mp3":
            path = DOWNLOAD_DIR / f"{safe}.mp3"
            media_type = "audio/mpeg"
        elif kind in ("txt", "plain", "srt", "json"):
            path = output_path_for(TRANSCRIPT_DIR, safe, kind)
            media_type = "text/plain; charset=utf-8"
        else:
            raise HTTPException(status_code=400, detail="Unsupported file kind")
        if not path.is_file():
            raise HTTPException(status_code=404, detail="File not found")
        return FileResponse(path=str(path), filename=path.name, media_type=media_type)

    @app.get("/api/text/{stem}")
    async def api_read_text(stem: str) -> dict[str, str]:
        safe = _safe_stem(stem)
        out: dict[str, str] = {"stem": safe, "txt": "", "plain": "", "srt": ""}
        for fmt in ("txt", "plain", "srt"):
            p = output_path_for(TRANSCRIPT_DIR, safe, fmt)
            if p.is_file():
                out[fmt] = p.read_text(encoding="utf-8")
        return out

    @app.get("/api/export/zip")
    async def api_export_zip():
        TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
        files = [p for p in TRANSCRIPT_DIR.iterdir() if p.is_file()]
        if not files:
            raise HTTPException(status_code=404, detail="No transcripts saved yet.")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in files:
                zf.write(p, arcname=p.name)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="application/zip",
            headers={"Content-Disposition": 'attachment; filename="transcripts.zip"'},
        )

    @app.post("/api/open-folder/{folder}")
    async def api_open_folder(folder: str) -> dict[str, Any]:
        target = (DOWNLOAD_DIR if folder == "downloads" else TRANSCRIPT_DIR).resolve()
        target.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(target))  # type: ignore[attr-defined]
        return {"ok": True, "path": str(target)}

    return app


app = create_app()


def run() -> None:
    uvicorn.run("yt_transcriber.web:app", host="127.0.0.1", port=8010, reload=False)


if __name__ == "__main__":
    run()

import json
from pathlib import Path

from yt_transcriber.downloader import load_urls
from yt_transcriber.formatters import format_timestamp_srt, parse_formats, save_transcript
from yt_transcriber.models import Segment, TranscriptResult


def test_load_urls_dedupes_and_ignores_comments(tmp_path: Path) -> None:
    links_file = tmp_path / "links.txt"
    links_file.write_text(
        "# comment\n\nhttps://youtu.be/aaa\nhttps://youtu.be/bbb\n",
        encoding="utf-8",
    )
    urls = load_urls(["https://youtu.be/aaa"], links_file)
    assert urls == ["https://youtu.be/aaa", "https://youtu.be/bbb"]


def test_srt_timestamp_rounding() -> None:
    assert format_timestamp_srt(59.9999) == "00:01:00,000"
    assert format_timestamp_srt(3661.25) == "01:01:01,250"


def test_save_transcript_preserves_sinhala_zwj(tmp_path: Path) -> None:
    sinhala_text = "ශ්‍රී ලංකාව"
    assert "\u200d" in sinhala_text

    result = TranscriptResult(
        audio_path=Path("sample.mp3"),
        language="si",
        language_probability=0.98,
        backend="faster-whisper",
        model_name="large-v3-turbo",
        segments=[Segment(start=0.0, end=2.5, text=sinhala_text)],
    )
    formats = parse_formats("txt,plain,srt,json")
    save_transcript(result, tmp_path, formats)

    assert sinhala_text in (tmp_path / "sample.txt").read_text(encoding="utf-8")
    assert sinhala_text in (tmp_path / "sample.plain.txt").read_text(encoding="utf-8")
    assert sinhala_text in (tmp_path / "sample.srt").read_text(encoding="utf-8")

    raw_json = (tmp_path / "sample.json").read_text(encoding="utf-8")
    assert sinhala_text in raw_json
    assert json.loads(raw_json)["text"] == sinhala_text


def test_web_app_status_and_ui_offline() -> None:
    from fastapi.testclient import TestClient

    from yt_transcriber.web import create_app

    with TestClient(create_app()) as client:
        r_home = client.get("/")
        assert r_home.status_code == 200
        assert "LankaScribe" in r_home.text
        assert "සිංහල" in r_home.text

        r_logo = client.get("/favicon.svg")
        assert r_logo.status_code == 200
        assert "<svg" in r_logo.text

        r_status = client.get("/api/status")
        assert r_status.status_code == 200
        assert r_status.json()["ok"] is True

        r_bad = client.post("/api/jobs", json={"links_text": ""})
        assert r_bad.status_code == 400


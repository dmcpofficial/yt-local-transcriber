from pathlib import Path

DOWNLOAD_DIR = Path("downloads")
TRANSCRIPT_DIR = Path("transcripts")
ARCHIVE_FILENAME = ".downloaded.txt"

DEFAULT_WHISPER_MODEL = "large-v3-turbo"
DEFAULT_SINHALA_MODEL = "SinhaSpeech/whisper-small-sinhala-run12-best"
DEFAULT_FORMATS = ("txt", "srt", "json")
SUPPORTED_FORMATS = ("txt", "plain", "srt", "json")
